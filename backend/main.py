"""
应用入口模块
- 创建 FastAPI 应用实例，注册所有 REST API 路由
- 管理应用生命周期（启动时建表、初始化默认用户）
- 全局异常兜底处理（Exception Handler），防止内部错误暴露给用户
- 请求日志中间件，记录每个请求的方法、路径、状态码和耗时
- 依赖注入：JWT 认证（get_current_user）、管理员权限检查（require_admin）
- API 路由：知识库 CRUD、AI 对话（SSE 流式）、OCR 识别导入、用户管理
"""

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

# 密码哈希上下文，用于用户密码的加密和验证
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
# HTTP Bearer 认证方案，从请求头提取 JWT token
security = HTTPBearer()


def init_default_users():
    """
    初始化默认用户（admin、teacher）
    ——在应用启动时调用，确保系统至少有两个可用账号，避免首次启动无用户可登录。
    如果数据库中已存在同名用户则跳过，不会重复创建。
    """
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
    """
    从请求的 Bearer token 中解析 JWT → 查数据库 → 返回当前登录用户。
    流程：解码 JWT 获取 user_id（sub 字段），再到 User 表查找对应记录。
    任一环节失败均返回 401 未授权。
    """
    token = credentials.credentials
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无法验证凭据",
        headers={"WWW-Authenticate": "Bearer"},
    )
    # 第一步：解码 JWT，提取用户 ID
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    # 第二步：根据 user_id 查询数据库，确认用户存在
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise credentials_exception
        return user
    finally:
        db.close()


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """
    管理员权限守卫：先通过 get_current_user 认证身份，再检查角色是否为 admin。
    非管理员访问受保护路由时返回 403 禁止访问。
    """
    if current_user.role != UserRole.admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅管理员可访问")
    return current_user


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    应用生命周期管理：
    - 启动时：自动创建所有 ORM 模型对应的数据库表，然后初始化默认用户
    - 关闭时：执行清理（yield 之后的代码）
    """
    # 启动阶段：建表 + 种子数据
    Base.metadata.create_all(bind=engine)
    init_default_users()
    yield
    # 关闭阶段（可在此添加资源释放逻辑）


# ============================================================
# FastAPI 应用实例
# - 配置 CORS 允许前端 localhost:3000 跨域访问
# - 注册认证路由（/api/auth/*）
# ============================================================
app = FastAPI(
    title="AI 学生管理系统",
    description="AI Student Management System API",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS 跨域配置：仅允许开发环境前端地址，生产环境需调整 allow_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册认证相关路由（登录、注册等）
app.include_router(auth_router)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    全局异常兜底处理器——捕获所有未被路由层 catch 的异常，
    记录详细错误日志，并向前端返回统一的 500 错误响应，
    避免敏感的内部错误信息泄露。
    """
    logger.critical(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "服务器内部错误，请稍后重试"},
    )


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """
    请求日志中间件——记录每个 HTTP 请求的方法、路径、响应状态码和耗时，
    方便排查问题和性能分析。
    """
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


# ============================================================
# 知识库管理 API
# ============================================================

@app.get("/api/knowledge/documents")
def get_knowledge_documents(current_user: User = Depends(get_current_user)):
    """获取知识库中所有已索引的文档列表"""
    return knowledge.list_documents()


@app.get("/api/knowledge/files")
def get_uploaded_files(current_user: User = Depends(get_current_user)):
    """获取所有已上传的原始文件列表"""
    return knowledge.get_uploaded_files()


@app.post("/api/knowledge/upload")
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """
    上传知识库文档：接收文件 → 校验格式（xlsx/xls/pdf/txt/csv）→ 保存到本地 →
    调用 ingest 将内容索引到向量知识库中。
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")
    # 校验文件扩展名
    suffix = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if suffix not in ("xlsx", "xls", "pdf", "txt", "csv"):
        raise HTTPException(status_code=400, detail=f"不支持的文件格式：.{suffix}")

    # 保存文件到本地
    save_path = knowledge.DATA_DIR / file.filename
    content = await file.read()
    save_path.write_bytes(content)

    # 将文件内容索引到向量知识库
    result = knowledge.ingest_file(file.filename)
    return result


@app.delete("/api/knowledge/files/{filename}")
def delete_document(
    filename: str,
    current_user: User = Depends(get_current_user),
):
    """删除指定文件及其向量索引"""
    ok = knowledge.delete_file(filename)
    if not ok:
        raise HTTPException(status_code=404, detail="文件不存在")
    return {"deleted": True, "filename": filename}


# ============================================================
# 请求/响应数据模型
# ============================================================

class ChatRequest(BaseModel):
    """AI 对话请求体：包含对话历史消息列表"""
    messages: list[dict]


class ConfirmRequest(BaseModel):
    """危险操作确认请求体：包含待确认的操作数据"""
    confirm_data: dict


class CreateUserRequest(BaseModel):
    """管理员创建用户请求体"""
    username: str
    password: str
    role: str


class UpdateUserRoleRequest(BaseModel):
    """管理员修改用户角色请求体"""
    user_id: str
    new_role: str


# ============================================================
# 管理员用户管理 API（均需要 admin 权限）
# ============================================================

@app.get("/api/admin/users")
def admin_list_users(current_user: User = Depends(require_admin)):
    """管理员查看所有用户列表"""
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
    """管理员创建新用户（指定用户名、密码、角色）"""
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
    """管理员删除指定用户"""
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
    """管理员修改指定用户的角色（如教师 ↔ 管理员）"""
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


# ============================================================
# AI 对话 API
# ============================================================

@app.post("/api/chat")
async def chat(
    body: ChatRequest,
    current_user: User = Depends(get_current_user),
):
    """
    AI 对话接口（SSE 流式响应）
    - 根据当前用户身份创建 AI Agent（绑定权限和数据范围）
    - 以 Server-Sent Events 流式返回 AI 的回复内容，实现打字机效果
    """
    agent = create_agent(current_user)

    async def event_generator():
        """异步生成器：逐条产出 SSE 事件"""
        async for event in agent.run(body.messages):
            yield event

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # 禁用 Nginx 缓冲，确保流式输出即时推送
        },
    )


@app.post("/api/chat/confirm")
def chat_confirm(
    body: ConfirmRequest,
    current_user: User = Depends(get_current_user),
):
    """
    危险操作确认接口——当 AI 对话中涉及增删改等敏感操作时，
    前端弹出确认框，用户确认后将确认数据提交到此接口实际执行。
    """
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


# ============================================================
# OCR 识别与批量导入 API
# ============================================================

class BatchImportRequest(BaseModel):
    """
    OCR 批量导入请求体
    - names: OCR 识别出的姓名列表（含 class_hint 等字段）
    - default_class: 默认班级，用于未匹配到班级的学生
    """
    names: list[dict]
    default_class: str = ""


@app.post("/api/ocr/recognize")
async def ocr_recognize(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """
    OCR 图片识别接口——上传学生名单图片，调用 OCR 引擎识别其中的姓名。
    校验图片格式（jpg/png/webp/gif/bmp）和大小（≤10MB），
    在线程池中异步执行以避免阻塞事件循环。
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名为空")
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in ("jpg", "jpeg", "png", "webp", "gif", "bmp"):
        raise HTTPException(status_code=400, detail=f"不支持的图片格式：.{ext}")

    try:
        image_bytes = await file.read()
        # 限制图片大小上限为 10MB
        if len(image_bytes) > 10 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="图片大小不能超过 10MB")

        import asyncio
        # 在线程池中执行 OCR 识别，避免阻塞异步事件循环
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
    """
    OCR 批量导入接口——将 OCR 识别出的学生姓名批量录入系统。
    接收识别结果中的姓名列表和默认班级，调用 tools.batch_add_students 执行入库。
    """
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
    """根路径健康检查"""
    return {"message": "AI 学生管理系统 API 运行中"}
