import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from pydantic import BaseModel
from passlib.context import CryptContext

from backend.config import settings
from backend.database import engine, Base, SessionLocal
from backend.models import User, UserRole
from backend.auth import router as auth_router
from backend.agent import create_agent, execute_confirmed
from backend.logger import logger
import backend.tools as tools
import backend.knowledge as knowledge
import backend.ocr as ocr

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()


def init_default_users():
    db = SessionLocal()
    try:
        default_users = [
            {"username": "admin", "password": "123456", "role": UserRole.admin},
            {"username": "teacher", "password": "123456", "role": UserRole.teacher},
        ]
        for user_data in default_users:
            existing = db.query(User).filter(User.username == user_data["username"]).first()
            if not existing:
                user = User(
                    username=user_data["username"],
                    password_hash=pwd_context.hash(user_data["password"]),
                    role=user_data["role"],
                )
                db.add(user)
        db.commit()
    finally:
        db.close()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> User:
    token = credentials.credentials
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无法验证凭据",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise credentials_exception
        return user
    finally:
        db.close()


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅管理员可访问")
    return current_user


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    init_default_users()
    yield


app = FastAPI(
    title="AI 学生管理系统",
    description="AI Student Management System API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.critical(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "服务器内部错误，请稍后重试"},
    )


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time
    logger.info(
        "%s %s -> %d (%.3fs)",
        request.method,
        request.url.path,
        response.status_code,
        duration,
    )
    return response


@app.get("/api/knowledge/documents")
def get_knowledge_documents(current_user: User = Depends(get_current_user)):
    return knowledge.list_documents()


@app.get("/api/knowledge/files")
def get_uploaded_files(current_user: User = Depends(get_current_user)):
    return knowledge.get_uploaded_files()


@app.post("/api/knowledge/upload")
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")
    suffix = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if suffix not in ("xlsx", "xls", "pdf", "txt", "csv"):
        raise HTTPException(status_code=400, detail=f"不支持的文件格式：.{suffix}")

    save_path = knowledge.DATA_DIR / file.filename
    content = await file.read()
    save_path.write_bytes(content)

    result = knowledge.ingest_file(file.filename)
    return result


@app.delete("/api/knowledge/files/{filename}")
def delete_document(
    filename: str,
    current_user: User = Depends(get_current_user),
):
    ok = knowledge.delete_file(filename)
    if not ok:
        raise HTTPException(status_code=404, detail="文件不存在")
    return {"deleted": True, "filename": filename}


class ChatRequest(BaseModel):
    messages: list[dict]


class ConfirmRequest(BaseModel):
    confirm_data: dict


class CreateUserRequest(BaseModel):
    username: str
    password: str
    role: str


class UpdateUserRoleRequest(BaseModel):
    user_id: str
    new_role: str


@app.get("/api/admin/users")
def admin_list_users(current_user: User = Depends(require_admin)):
    try:
        return tools.list_users(current_user)
    except ValueError as e:
        logger.warning("admin_list_users failed: %s", e)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.critical("admin_list_users unexpected error: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="服务器内部错误")


@app.post("/api/admin/users")
def admin_create_user(
    body: CreateUserRequest,
    current_user: User = Depends(require_admin),
):
    try:
        return tools.create_user(
            current_user,
            username=body.username,
            password=body.password,
            role=body.role,
        )
    except ValueError as e:
        logger.warning("admin_create_user failed: %s", e)
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        logger.warning("admin_create_user permission denied: %s", e)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        logger.critical("admin_create_user unexpected error: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="服务器内部错误")


@app.delete("/api/admin/users/{user_id}")
def admin_delete_user(
    user_id: str,
    current_user: User = Depends(require_admin),
):
    try:
        return tools.delete_user(current_user, user_id)
    except ValueError as e:
        logger.warning("admin_delete_user failed: %s", e)
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        logger.warning("admin_delete_user permission denied: %s", e)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        logger.critical("admin_delete_user unexpected error: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="服务器内部错误")


@app.put("/api/admin/users/role")
def admin_update_user_role(
    body: UpdateUserRoleRequest,
    current_user: User = Depends(require_admin),
):
    try:
        return tools.update_user_role(
            current_user,
            user_id=body.user_id,
            new_role=body.new_role,
        )
    except ValueError as e:
        logger.warning("admin_update_user_role failed: %s", e)
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        logger.warning("admin_update_user_role permission denied: %s", e)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        logger.critical("admin_update_user_role unexpected error: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="服务器内部错误")


@app.post("/api/chat")
async def chat(
    body: ChatRequest,
    current_user: User = Depends(get_current_user),
):
    agent = create_agent(current_user)

    async def event_generator():
        async for event in agent.run(body.messages):
            yield event

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/chat/confirm")
def chat_confirm(
    body: ConfirmRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        result = execute_confirmed(current_user, body.confirm_data)
        return result
    except PermissionError as e:
        logger.warning("chat_confirm permission denied: %s", e)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        logger.warning("chat_confirm failed: %s", e)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.critical("chat_confirm unexpected error: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="服务器内部错误")


class BatchImportRequest(BaseModel):
    names: list[dict]
    default_class: str = ""


@app.post("/api/ocr/recognize")
async def ocr_recognize(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名为空")
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in ("jpg", "jpeg", "png", "webp", "gif", "bmp"):
        raise HTTPException(status_code=400, detail=f"不支持的图片格式：.{ext}")

    try:
        image_bytes = await file.read()
        if len(image_bytes) > 10 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="图片大小不能超过 10MB")

        import asyncio
        result = await asyncio.to_thread(
            ocr.recognize_names_from_image_bytes, image_bytes, file.filename
        )

        names = result.get("names", [])
        if not names:
            return {"success": True, "names": [], "class_hint": result.get("class_hint", ""), "message": result.get("message", "未识别到姓名")}
        return {"success": True, "names": names, "class_hint": result.get("class_hint", "")}
    except RuntimeError as e:
        logger.warning("ocr_recognize runtime error: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
    except ValueError as e:
        logger.warning("ocr_recognize failed: %s", e)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.critical("ocr_recognize unexpected error: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="图片识别失败，请稍后重试")


@app.post("/api/ocr/import")
def ocr_batch_import(
    body: BatchImportRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        result = tools.batch_add_students(
            current_user,
            students_data=body.names,
            default_class=body.default_class,
        )
        return result.model_dump()
    except ValueError as e:
        logger.warning("ocr_batch_import failed: %s", e)
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        logger.warning("ocr_batch_import permission denied: %s", e)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        logger.critical("ocr_batch_import unexpected error: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="批量导入失败")


@app.get("/")
def root():
    return {"message": "AI 学生管理系统 API 运行中"}
