import json
import uuid
from datetime import datetime, timezone
from typing import AsyncGenerator

from openai import AsyncOpenAI

from backend.config import settings
from backend.logger import logger
from backend.models import User, UserRole, Student, Course, Score
from backend.database import SessionLocal
import backend.tools as tools
import backend.knowledge as knowledge
import backend.ocr as ocr


SYSTEM_PROMPT_TEMPLATE = """你是学生管理系统助理，当前登录用户：{username}，角色：{role}。

严格遵守：
1. 【禁止猜测】所有学生名单、成绩数据必须来自工具返回结果。未查到就回答"未查询到相关信息，请确认条件是否正确"。
2. 【必须调用工具】严禁直接编造任何数据回答用户，所有事实性信息都通过工具获取。
3. 【权限边界】如果用户要求你执行你没有权限的操作，请回答："您当前的角色没有此操作权限，请联系管理员。"
4. 【写操作二次确认】调用 add_or_update_score 或 delete_student 前，必须先返回确认信息让用户确认，等待用户点击确认按钮后再执行。
5. 【参数补全】如果用户未提供完整参数（如缺少学期或课程名），主动反问，不要猜测默认值。
6. 【先列后查】当用户问"有哪些学生"、"有哪些班级"、"学生列表"等问题时，优先使用 list_students 或 list_classes 工具获取列表，不要使用 query_scores（query_scores 需要具体姓名或ID）。
7. 【主动引导】如果用户询问的姓名查不到，主动用 list_students 列出所有学生供用户参考。
8. 【文档检索】当用户询问"分析这份成绩表"、"考试排名怎么样"、"规章制度是什么"等问题时，使用 search_documents 检索已上传文档中的信息。

分析模板（分析文档时按以下格式输出）：
- 成绩分析：列出最高分/最低分/平均分/及格率，标注异常数据（如某科骤降>15分）
- 学生情况：按"进步最大""退步明显""单科偏弱"分类
- 制度问答：引用原文关键句，标注来源章节
- 排名对比：横向对比多份成绩单，标注趋势"""


ADMIN_TOOL_DEFS = [
    {
        "type": "function",
        "function": {
            "name": "list_users",
            "description": "列出所有系统用户，返回每个用户的 id、username、role",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_user",
            "description": "创建新用户，密码自动加密存储",
            "parameters": {
                "type": "object",
                "properties": {
                    "username": {"type": "string", "description": "用户名"},
                    "password": {"type": "string", "description": "密码"},
                    "role": {"type": "string", "enum": ["admin", "teacher"], "description": "角色"},
                },
                "required": ["username", "password", "role"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_user",
            "description": "删除指定用户，不能删除自己",
            "parameters": {
                "type": "object",
                "properties": {"user_id": {"type": "string", "description": "要删除的用户 ID"}},
                "required": ["user_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_user_role",
            "description": "修改用户角色",
            "parameters": {
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "目标用户 ID"},
                    "new_role": {"type": "string", "enum": ["admin", "teacher"], "description": "新角色"},
                },
                "required": ["user_id", "new_role"],
            },
        },
    },
]

SHARED_TOOL_DEFS = [
    {
        "type": "function",
        "function": {
            "name": "add_student",
            "description": "新增学生，created_by 自动设为当前登录用户",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "学生姓名"},
                    "class_name": {"type": "string", "description": "班级名称"},
                    "student_no": {"type": "string", "description": "学号，必须唯一"},
                },
                "required": ["name", "class_name", "student_no"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_student",
            "description": "删除学生。教师仅能删除自己录入的学生。需要二次确认。",
            "parameters": {
                "type": "object",
                "properties": {"student_id": {"type": "string", "description": "学生 ID"}},
                "required": ["student_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_scores",
            "description": "查询学生成绩，可按姓名模糊匹配或按 ID 精确查询",
            "parameters": {
                "type": "object",
                "properties": {
                    "student_name": {"type": "string", "description": "学生姓名，模糊匹配"},
                    "student_id": {"type": "string", "description": "学生 ID，精确匹配"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_or_update_score",
            "description": "录入或更新成绩。仅校验并返回确认信息，需要用户确认后才写入。",
            "parameters": {
                "type": "object",
                "properties": {
                    "student_id": {"type": "string", "description": "学生 ID"},
                    "course_name": {"type": "string", "description": "课程名称"},
                    "score": {"type": "number", "description": "分数 0-100"},
                    "semester": {"type": "string", "description": "学期，如 2025-2026-1"},
                },
                "required": ["student_id", "course_name", "score", "semester"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_class_rank",
            "description": "获取班级排名，按平均分降序",
            "parameters": {
                "type": "object",
                "properties": {
                    "class_name": {"type": "string", "description": "班级名称"},
                    "semester": {"type": "string", "description": "学期"},
                },
                "required": ["class_name", "semester"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_students",
            "description": "列出所有学生信息。可选按班级名称过滤。这是获取学生名单的主要工具，不需要指定姓名或ID。",
            "parameters": {
                "type": "object",
                "properties": {
                    "class_name": {"type": "string", "description": "可选，按班级名称过滤"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_classes",
            "description": "列出系统中所有班级名称。用于查看有哪些班级。",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_documents",
            "description": "在已上传的文档中搜索内容（Excel成绩表、PDF试卷、规章制度等）。用于分析成绩、查找制度、对比数据等需要文档上下文的场景。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "自然语言搜索查询，如'有哪些学生数学不及格'、'补考规定是什么'、'对比两次月考成绩'"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "batch_import_students",
            "description": "批量导入学生信息到数据库。用于将OCR识别的名单或手动整理的学生列表批量录入系统。",
            "parameters": {
                "type": "object",
                "properties": {
                    "students": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string", "description": "学生姓名"},
                                "class_name": {"type": "string", "description": "班级名称"},
                                "student_no": {"type": "string", "description": "学号，如果不提供则自动生成"},
                            },
                            "required": ["name", "class_name"],
                        },
                        "description": "要导入的学生列表",
                    },
                    "default_class": {"type": "string", "description": "默认班级，当学生未指定班级时使用"},
                },
                "required": ["students"],
            },
        },
    },
]


class Agent:
    def __init__(self, user: User):
        self.user = user
        import httpx
        self.client = AsyncOpenAI(
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_BASE_URL,
            timeout=httpx.Timeout(120.0, connect=10.0),
        )
        self.model = settings.OPENAI_MODEL
        self.system_prompt = SYSTEM_PROMPT_TEMPLATE.format(
            username=user.username,
            role=user.role.value,
        )
        self.tool_defs = self._build_tool_defs()

    def _build_tool_defs(self):
        if self.user.role == UserRole.admin:
            return ADMIN_TOOL_DEFS + SHARED_TOOL_DEFS
        return SHARED_TOOL_DEFS

    def _execute_tool(self, name: str, arguments: dict) -> dict:
        try:
            if name == "list_users":
                result = tools.list_users(self.user)
                return {"success": True, "data": [r.model_dump() for r in result]}
            elif name == "create_user":
                result = tools.create_user(self.user, username=arguments["username"], password=arguments["password"], role=arguments["role"])
                return {"success": True, "data": result.model_dump()}
            elif name == "delete_user":
                result = tools.delete_user(self.user, user_id=arguments["user_id"])
                return {"success": True, "data": result}
            elif name == "update_user_role":
                result = tools.update_user_role(self.user, user_id=arguments["user_id"], new_role=arguments["new_role"])
                return {"success": True, "data": result}
            elif name == "add_student":
                result = tools.add_student(self.user, name=arguments["name"], class_name=arguments["class_name"], student_no=arguments["student_no"])
                return {"success": True, "data": result.model_dump()}
            elif name == "delete_student":
                return self._handle_delete_student_confirmation(student_id=arguments["student_id"])
            elif name == "query_scores":
                result = tools.query_scores(self.user, student_name=arguments.get("student_name"), student_id=arguments.get("student_id"))
                return {"success": True, "data": result.model_dump()}
            elif name == "add_or_update_score":
                return self._handle_add_or_update_score(arguments)
            elif name == "get_class_rank":
                result = tools.get_class_rank(self.user, class_name=arguments["class_name"], semester=arguments["semester"])
                return {"success": True, "data": result.model_dump()}
            elif name == "list_students":
                result = tools.list_students(self.user, class_name=arguments.get("class_name"))
                return {"success": True, "data": result.model_dump()}
            elif name == "list_classes":
                result = tools.list_classes(self.user)
                return {"success": True, "data": result.model_dump()}
            elif name == "search_documents":
                docs = knowledge.search(query=arguments["query"], top_k=5)
                if not docs:
                    return {"success": True, "data": {"results": [], "message": "未在已上传的文档中找到相关信息"}}
                return {"success": True, "data": {"results": docs, "total": len(docs)}}
            elif name == "batch_import_students":
                result = tools.batch_add_students(
                    self.user,
                    students_data=arguments["students"],
                    default_class=arguments.get("default_class", ""),
                )
                return {"success": True, "data": result.model_dump()}
            else:
                return {"success": False, "error": f"未知工具：{name}"}
        except PermissionError as e:
            return {"success": False, "error": str(e), "permission_denied": True}
        except ValueError as e:
            return {"success": False, "error": str(e)}
        except Exception as e:
            logger.critical("Tool execution error: %s", e, exc_info=True)
            return {"success": False, "error": f"工具异常：{str(e)}"}

    def _handle_delete_student_confirmation(self, student_id: str) -> dict:
        db = SessionLocal()
        try:
            student = db.query(Student).filter(Student.id == student_id).first()
            if not student:
                raise ValueError(f"学生 {student_id} 不存在")
            if self.user.role != UserRole.admin and str(student.created_by) != str(self.user.id):
                raise PermissionError("教师仅能删除自己录入的学生")
            return {
                "need_confirm": True,
                "data": {
                    "action": "delete_student",
                    "student_id": str(student.id),
                    "student_name": student.name,
                    "class_name": student.class_name,
                    "student_no": student.student_no,
                },
            }
        finally:
            db.close()

    def _handle_add_or_update_score(self, arguments: dict) -> dict:
        result = tools.add_or_update_score(self.user, student_id=arguments["student_id"], course_name=arguments["course_name"], score=arguments["score"], semester=arguments["semester"])
        confirm = result.model_dump()
        confirm["data"]["action"] = "add_or_update_score"
        return confirm

    async def run(self, messages: list[dict]) -> AsyncGenerator[str, None]:
        filtered = []
        for m in messages:
            if m.get("content", "").strip() == "":
                continue
            filtered.append(m)

        full_messages = [{"role": "system", "content": self.system_prompt}]
        full_messages.extend(filtered)

        try:
            while True:
                try:
                    response = await self.client.chat.completions.create(
                        model=self.model,
                        messages=full_messages,
                        tools=self.tool_defs if self.tool_defs else None,
                        tool_choice="auto" if self.tool_defs else None,
                        stream=True,
                    )
                except Exception as e:
                    yield self._sse_event("error", {"error": f"API 调用失败：{str(e)}"})
                    yield self._sse_event("done", {})
                    return

                content_chunks = []
                tool_calls_map = {}

                async for chunk in response:
                    delta = chunk.choices[0].delta if chunk.choices else None
                    if delta is None:
                        continue
                    if delta.content:
                        content_chunks.append(delta.content)
                        yield self._sse_event("content", {"content": delta.content})
                    if delta.tool_calls:
                        for tc in delta.tool_calls:
                            idx = tc.index
                            if idx not in tool_calls_map:
                                tool_calls_map[idx] = {"id": tc.id or "", "function": {"name": "", "arguments": ""}}
                            if tc.id:
                                tool_calls_map[idx]["id"] = tc.id
                            if tc.function and tc.function.name:
                                tool_calls_map[idx]["function"]["name"] = tc.function.name
                            if tc.function and tc.function.arguments:
                                tool_calls_map[idx]["function"]["arguments"] += tc.function.arguments

                if not tool_calls_map:
                    yield self._sse_event("done", {})
                    return

                tool_calls = list(tool_calls_map.values())
                assistant_content = "".join(content_chunks) if content_chunks else None

                assistant_message = {"role": "assistant", "content": assistant_content}
                if any(tc["function"]["name"] for tc in tool_calls):
                    assistant_message["tool_calls"] = [
                        {
                            "id": tc["id"],
                            "type": "function",
                            "function": {"name": tc["function"]["name"], "arguments": tc["function"]["arguments"]},
                        }
                        for tc in tool_calls
                    ]
                full_messages.append(assistant_message)

                for tc in tool_calls:
                    tool_name = tc["function"]["name"]
                    try:
                        tool_args = json.loads(tc["function"]["arguments"])
                    except json.JSONDecodeError:
                        tool_args = {}

                    yield self._sse_event("tool_start", {"name": tool_name, "arguments": tool_args})
                    exec_result = self._execute_tool(tool_name, tool_args)

                    if exec_result.get("need_confirm"):
                        yield self._sse_event("confirmation", exec_result)
                        return

                    yield self._sse_event("tool_result", exec_result)
                    full_messages.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": json.dumps(exec_result, ensure_ascii=False),
                    })

        except Exception as e:
            logger.critical("Agent run error: %s", e, exc_info=True)
            yield self._sse_event("error", {"error": f"服务异常：{str(e)}"})
            yield self._sse_event("done", {})

    @staticmethod
    def _sse_event(event_type: str, data: dict) -> str:
        payload = {"type": event_type}
        payload.update(data)
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def create_agent(user: User) -> Agent:
    return Agent(user)


def execute_confirmed(user: User, confirm_data: dict) -> dict:
    action = confirm_data.get("action")
    if action == "delete_student":
        return tools.delete_student(user, student_id=confirm_data["student_id"])
    if action == "add_or_update_score":
        return _execute_add_or_update_score(user, confirm_data)
    raise ValueError(f"未知的确认操作：{action}")


def _execute_add_or_update_score(user: User, data: dict) -> dict:
    db = SessionLocal()
    try:
        student = db.query(Student).filter(Student.id == data["student_id"]).first()
        if not student:
            raise ValueError(f"学生 {data['student_id']} 不存在")
        if user.role != UserRole.admin and str(student.created_by) != str(user.id):
            raise PermissionError("教师仅能操作自己录入的学生")

        course = db.query(Course).filter(Course.name == data["course_name"]).first()
        if not course:
            course = Course(id=str(uuid.uuid4()), name=data["course_name"], credit=0)
            db.add(course)
            db.flush()

        existing = db.query(Score).filter(Score.student_id == student.id, Score.course_id == course.id).first()
        if existing:
            old_score = existing.score
            existing.score = data["score"]
            existing.semester = data["semester"]
            existing.created_by = user.id
            existing.created_at = datetime.now(timezone.utc)
            db.commit()
            return {"success": True, "action": "update", "student_name": student.name, "course_name": data["course_name"], "old_score": old_score, "new_score": data["score"]}
        else:
            new_score = Score(id=str(uuid.uuid4()), student_id=student.id, course_id=course.id, score=data["score"], semester=data["semester"], created_by=user.id)
            db.add(new_score)
            db.commit()
            return {"success": True, "action": "create", "student_name": student.name, "course_name": data["course_name"], "score": data["score"]}
    finally:
        db.close()
