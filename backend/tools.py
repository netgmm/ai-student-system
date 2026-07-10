"""
业务工具函数模块 —— 所有数据库操作的实现层
- 提供学生、成绩、用户的完整 CRUD 函数，被 Agent 和 REST API 共同调用
- 细粒度权限校验：教师（teacher）只能操作自己创建的学生，管理员（admin）不受限制
- 每个函数都定义了 Pydantic 输入/输出模型，用于 Agent 的 Function Calling schema 生成
- 包含的功能：学生管理（增删查/列表/班级列表）、成绩管理（录入确认/查询/班级排名）、
  用户管理（列表/创建/删除/改角色）、批量导入（OCR 识别结果批量入库，自动去重+生成学号）
- 成绩录入采用二次确认模式：只做校验和返回确认数据，不直接写入数据库
"""

from typing import Optional

from pydantic import BaseModel, Field
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.database import SessionLocal
from backend.models import User, UserRole, Student, Course, Score

# bcrypt 密码加密上下文，用于哈希和验证用户密码
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ──────────────────── 用户管理相关 Pydantic 模型 ────────────────────

class ListUsersOutput(BaseModel):
    """用户列表输出模型 —— list_users 函数的返回类型"""
    id: str
    username: str
    role: str


class CreateUserInput(BaseModel):
    """创建用户输入模型 —— 用于 Agent Function Calling 的 schema 生成"""
    description: str = "创建新用户（仅管理员可调用）"
    username: str = Field(..., description="用户名")
    password: str = Field(..., description="密码")
    role: str = Field(..., description="角色：admin 或 teacher")


class CreateUserOutput(BaseModel):
    """创建用户输出模型 —— create_user 函数返回值"""
    id: str
    username: str
    role: str


class DeleteUserInput(BaseModel):
    """删除用户输入模型 —— 用于 Agent Function Calling 的 schema 生成"""
    description: str = "删除指定用户（仅管理员可调用，禁止删除自己）"
    user_id: str = Field(..., description="要删除的用户 ID（UUID）")


class UpdateUserRoleInput(BaseModel):
    """修改用户角色输入模型 —— 用于 Agent Function Calling 的 schema 生成"""
    description: str = "修改用户角色（仅管理员可调用）"
    user_id: str = Field(..., description="目标用户 ID（UUID）")
    new_role: str = Field(..., description="新角色：admin 或 teacher")

# ──────────────────── 学生管理相关 Pydantic 模型 ────────────────────

class AddStudentInput(BaseModel):
    """新增学生输入模型 —— 用于 Agent Function Calling 的 schema 生成"""
    description: str = "新增学生（教师和管理员可用，created_by 自动设为当前用户）"
    name: str = Field(..., description="学生姓名")
    class_name: str = Field(..., description="班级名称")
    student_no: str = Field(..., description="学号（唯一）")


class AddStudentOutput(BaseModel):
    """新增学生输出模型 —— add_student 函数返回值"""
    id: str
    name: str
    class_name: str
    student_no: str


class DeleteStudentInput(BaseModel):
    """删除学生输入模型 —— 用于 Agent Function Calling 的 schema 生成"""
    description: str = "删除学生（教师仅能删除自己录入的学生，管理员可删除任意学生）"
    student_id: str = Field(..., description="学生 ID（UUID）")

# ──────────────────── 成绩查询相关 Pydantic 模型 ────────────────────

class QueryScoresInput(BaseModel):
    """成绩查询输入模型 —— 支持按姓名模糊匹配或按 ID 精确查询"""
    description: str = (
        "查询学生成绩。可通过 student_name 或 student_id 指定学生。"
        "教师只能查看自己录入的学生的成绩，管理员可查看所有。"
    )
    student_name: Optional[str] = Field(None, description="学生姓名（模糊匹配）")
    student_id: Optional[str] = Field(None, description="学生 ID（UUID）")


class ScoreItem(BaseModel):
    """单条成绩项模型 —— 包含课程名、分数、学期和学分"""
    course_name: str
    score: float
    semester: str
    credit: int


class QueryScoresOutput(BaseModel):
    """成绩查询输出模型 —— query_scores 函数返回值"""
    student_id: str
    student_name: str
    class_name: str
    scores: list[ScoreItem]

# ──────────────────── 成绩录入相关 Pydantic 模型 ────────────────────

class AddOrUpdateScoreInput(BaseModel):
    """成绩录入输入模型 —— 二次确认模式，仅校验不直接写入数据库"""
    description: str = (
        "录入或更新成绩。仅做数据校验并返回待确认信息，不直接写入数据库。"
        "教师仅能操作自己录入的学生，管理员可操作所有学生。"
    )
    student_id: str = Field(..., description="学生 ID（UUID）")
    course_name: str = Field(..., description="课程名称")
    score: float = Field(..., ge=0, le=100, description="分数（0-100）")
    semester: str = Field(..., description="学期，如 '2025-2026-1'")


class AddOrUpdateScoreOutput(BaseModel):
    """成绩录入输出模型 —— 返回 need_confirm=True 和校验过的待确认数据"""
    need_confirm: bool = True
    data: dict

# ──────────────────── 班级排名相关 Pydantic 模型 ────────────────────

class GetClassRankInput(BaseModel):
    """班级排名查询输入模型 —— 按班级和学期查询"""
    description: str = "获取班级排名（所有用户均可调用，按平均分降序排列）"
    class_name: str = Field(..., description="班级名称")
    semester: str = Field(..., description="学期，如 '2025-2026-1'")


class RankItem(BaseModel):
    """排名条目模型 —— 单个学生在班级中的排名信息"""
    rank: int
    student_id: str
    student_name: str
    average_score: float
    course_count: int


class GetClassRankOutput(BaseModel):
    """班级排名输出模型 —— get_class_rank 函数返回值"""
    class_name: str
    semester: str
    rankings: list[RankItem]

# ──────────────────── 学生列表 / 班级列表相关 Pydantic 模型 ────────────────────

class StudentInfo(BaseModel):
    """学生基本信息模型 —— 用于列表展示"""
    id: str
    name: str
    class_name: str
    student_no: str


class ListStudentsOutput(BaseModel):
    """学生列表输出模型 —— list_students 函数返回值"""
    total: int
    students: list[StudentInfo]


class ListClassesOutput(BaseModel):
    """班级列表输出模型 —— list_classes 函数返回值"""
    classes: list[str]


# ──────────────────── 权限与数据库会话辅助函数 ────────────────────

def _require_admin(user: User):
    """管理员权限校验：非管理员调用时抛出 PermissionError"""
    if user.role != UserRole.admin:
        raise PermissionError("仅管理员可执行此操作")


def _get_db() -> Session:
    """获取数据库会话的工厂函数，调用方负责在 finally 中关闭会话"""
    db = SessionLocal()
    try:
        return db
    except Exception:
        db.close()
        raise

# ──────────────────── 用户管理业务函数 ────────────────────

def list_users(current_user: User) -> list[ListUsersOutput]:
    """列出所有用户 —— 仅管理员可调用"""
    _require_admin(current_user)
    db = _get_db()
    try:
        users = db.query(User).all()
        return [
            ListUsersOutput(id=str(u.id), username=u.username, role=u.role.value)
            for u in users
        ]
    finally:
        db.close()


def create_user(current_user: User, username: str, password: str, role: str) -> CreateUserOutput:
    """创建新用户 —— 校验角色有效性、检查用户名唯一性、bcrypt 哈希密码后入库"""
    _require_admin(current_user)
    # 校验角色值是否合法
    if role not in (UserRole.admin.value, UserRole.teacher.value):
        raise ValueError(f"无效的角色：{role}，可选值为 admin 或 teacher")

    db = _get_db()
    try:
        # 检查用户名是否已存在
        existing = db.query(User).filter(User.username == username).first()
        if existing:
            raise ValueError(f"用户名 {username} 已存在")

        user = User(
            username=username,
            password_hash=pwd_context.hash(password),
            role=UserRole(role),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return CreateUserOutput(id=str(user.id), username=user.username, role=user.role.value)
    finally:
        db.close()


def delete_user(current_user: User, user_id: str) -> dict:
    """删除用户 —— 禁止删除自己，仅管理员可操作"""
    _require_admin(current_user)
    # 禁止删除当前登录的管理员自身
    if str(current_user.id) == user_id:
        raise ValueError("禁止删除自己")

    db = _get_db()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise ValueError(f"用户 {user_id} 不存在")
        db.delete(user)
        db.commit()
        return {"deleted": True, "user_id": user_id}
    finally:
        db.close()


def update_user_role(current_user: User, user_id: str, new_role: str) -> dict:
    """修改用户角色 —— 校验新角色有效性，仅管理员可操作"""
    _require_admin(current_user)
    # 校验新角色值是否合法
    if new_role not in (UserRole.admin.value, UserRole.teacher.value):
        raise ValueError(f"无效的角色：{new_role}，可选值为 admin 或 teacher")

    db = _get_db()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise ValueError(f"用户 {user_id} 不存在")
        user.role = UserRole(new_role)
        db.commit()
        return {"user_id": user_id, "new_role": new_role}
    finally:
        db.close()

# ──────────────────── 学生管理业务函数 ────────────────────

def add_student(
    current_user: User, name: str, class_name: str, student_no: str
) -> AddStudentOutput:
    """新增学生 —— 检查学号唯一性，自动设置 created_by 为当前用户"""
    db = _get_db()
    try:
        # 学号唯一性检查
        existing = db.query(Student).filter(Student.student_no == student_no).first()
        if existing:
            raise ValueError(f"学号 {student_no} 已存在")

        student = Student(
            name=name,
            class_name=class_name,
            student_no=student_no,
            created_by=current_user.id,
        )
        db.add(student)
        db.commit()
        db.refresh(student)
        return AddStudentOutput(
            id=str(student.id),
            name=student.name,
            class_name=student.class_name,
            student_no=student.student_no,
        )
    finally:
        db.close()


def delete_student(current_user: User, student_id: str) -> dict:
    """删除学生 —— 管理员可删除任意学生，教师仅能删除自己录入的学生，同时级联删除相关成绩"""
    db = _get_db()
    try:
        student = db.query(Student).filter(Student.id == student_id).first()
        if not student:
            raise ValueError(f"学生 {student_id} 不存在")

        # 非管理员只能删除自己创建的学生
        if current_user.role != UserRole.admin:
            if str(student.created_by) != str(current_user.id):
                raise PermissionError("教师仅能删除自己录入的学生")

        # 先删除该学生的所有成绩记录，再删除学生本身
        db.query(Score).filter(Score.student_id == student.id).delete()
        db.delete(student)
        db.commit()
        return {"deleted": True, "student_id": student_id}
    finally:
        db.close()

# ──────────────────── 成绩管理业务函数 ────────────────────

def query_scores(
    current_user: User,
    student_name: Optional[str] = None,
    student_id: Optional[str] = None,
) -> QueryScoresOutput:
    """查询学生成绩 —— 支持按姓名模糊匹配或按 ID 精确查询，教师只能查看自己学生的成绩"""
    if not student_name and not student_id:
        raise ValueError("请提供 student_name 或 student_id")

    db = _get_db()
    try:
        query = db.query(Student)
        # 优先按 ID 精确查找
        if student_id:
            query = query.filter(Student.id == student_id)
        elif student_name:
            # 按姓名模糊匹配（ILIKE 不区分大小写）
            query = query.filter(Student.name.ilike(f"%{student_name}%"))

        # 教师只能查询自己录入的学生
        if current_user.role != UserRole.admin:
            query = query.filter(Student.created_by == current_user.id)

        student = query.first()
        if not student:
            raise ValueError("未找到匹配的学生记录")

        # 联表查询成绩和课程信息
        scores = db.query(Score, Course).join(Course, Score.course_id == Course.id).filter(
            Score.student_id == student.id
        ).all()

        score_items = [
            ScoreItem(
                course_name=course.name,
                score=s.score,
                semester=s.semester,
                credit=course.credit,
            )
            for s, course in scores
        ]

        return QueryScoresOutput(
            student_id=str(student.id),
            student_name=student.name,
            class_name=student.class_name,
            scores=score_items,
        )
    finally:
        db.close()


def add_or_update_score(
    current_user: User, student_id: str, course_name: str, score: float, semester: str
) -> AddOrUpdateScoreOutput:
    """成绩录入二次确认 —— 仅做校验并返回待确认数据，不直接写入数据库。检查学生存在性、权限、分数范围和课程状态"""
    db = _get_db()
    try:
        # 检查学生是否存在
        student = db.query(Student).filter(Student.id == student_id).first()
        if not student:
            raise ValueError(f"学生 {student_id} 不存在")

        # 教师只能操作自己录入的学生
        if current_user.role != UserRole.admin:
            if str(student.created_by) != str(current_user.id):
                raise PermissionError("教师仅能操作自己录入的学生")

        # 分数范围校验
        if not (0 <= score <= 100):
            raise ValueError("分数必须在 0-100 之间")

        # 查找课程，如果不存在则标记需要创建
        course = db.query(Course).filter(Course.name == course_name).first()

        need_create_course = course is None

        # 检查是否已有该学生在该课程的成绩记录
        existing_score = None
        if not need_create_course:
            existing_score = (
                db.query(Score)
                .filter(
                    Score.student_id == student.id,
                    Score.course_id == course.id,
                )
                .first()
            )

        # 构建待确认数据，区分新增/更新操作
        confirm_data = {
            "student_id": str(student.id),
            "student_name": student.name,
            "course_name": course_name,
            "score": score,
            "semester": semester,
            "action": "update" if existing_score else "create",
            "course_exists": not need_create_course,
            "need_create_course": need_create_course,
        }

        # 如果是更新操作，附带旧分数信息
        if existing_score:
            confirm_data["old_score"] = existing_score.score
            confirm_data["score_id"] = str(existing_score.id)

        return AddOrUpdateScoreOutput(
            need_confirm=True,
            data=confirm_data,
        )
    finally:
        db.close()


def get_class_rank(
    current_user: User, class_name: str, semester: str
) -> GetClassRankOutput:
    """获取班级排名 —— 使用 SQL 聚合查询计算每位学生的平均分，按班级和学期过滤，按平均分降序排列"""
    db = _get_db()
    try:
        # AVG(score) + GROUP BY student.id 聚合查询，按平均分降序
        results = (
            db.query(
                Student,
                func.avg(Score.score).label("avg_score"),
                func.count(Score.id).label("course_count"),
            )
            .join(Score, Student.id == Score.student_id)
            .filter(Student.class_name == class_name, Score.semester == semester)
            .group_by(Student.id)
            .order_by(func.avg(Score.score).desc())
            .all()
        )

        rankings = []
        for rank_idx, (student, avg_score, course_count) in enumerate(results, start=1):
            rankings.append(
                RankItem(
                    rank=rank_idx,
                    student_id=str(student.id),
                    student_name=student.name,
                    average_score=round(float(avg_score), 2),
                    course_count=course_count,
                )
            )

        return GetClassRankOutput(
            class_name=class_name,
            semester=semester,
            rankings=rankings,
        )
    finally:
        db.close()

# ──────────────────── 学生列表 / 班级列表业务函数 ────────────────────

def list_students(
    current_user: User, class_name: Optional[str] = None
) -> ListStudentsOutput:
    """列出学生 —— 教师只能查看自己录入的学生，支持按班级名称过滤"""
    db = _get_db()
    try:
        query = db.query(Student)
        # 教师只能查看自己创建的学生
        if current_user.role != UserRole.admin:
            query = query.filter(Student.created_by == current_user.id)
        # 可选按班级过滤
        if class_name:
            query = query.filter(Student.class_name == class_name)
        students = query.order_by(Student.class_name, Student.student_no).all()
        return ListStudentsOutput(
            total=len(students),
            students=[
                StudentInfo(
                    id=str(s.id),
                    name=s.name,
                    class_name=s.class_name,
                    student_no=s.student_no,
                )
                for s in students
            ],
        )
    finally:
        db.close()


def list_classes(current_user: User) -> ListClassesOutput:
    """列出所有班级名称 —— 去重查询，教师只能看到自己学生的班级"""
    db = _get_db()
    try:
        # SELECT DISTINCT class_name，教师受 created_by 限制
        query = db.query(Student.class_name)
        if current_user.role != UserRole.admin:
            query = query.filter(Student.created_by == current_user.id)
        rows = query.distinct().order_by(Student.class_name).all()
        return ListClassesOutput(classes=[r[0] for r in rows if r[0]])
    finally:
        db.close()

# ──────────────────── 批量导入相关 Pydantic 模型 ────────────────────

class BatchStudentInput(BaseModel):
    """批量导入单条学生数据模型 —— 学号可为空，由系统自动生成"""
    name: str
    class_name: str
    student_no: str = ""


class BatchAddStudentsInput(BaseModel):
    """批量导入输入模型 —— 用于 Agent Function Calling 的 schema 生成"""
    description: str = "批量导入学生（从图片OCR识别结果导入）"
    students: list[BatchStudentInput]
    default_class: str = ""


class BatchAddStudentResult(BaseModel):
    """批量导入单条结果模型 —— 记录每个学生的导入状态和消息"""
    name: str
    class_name: str
    student_no: str
    status: str
    message: str = ""


class BatchAddStudentsOutput(BaseModel):
    """批量导入输出模型 —— batch_add_students 函数返回值，含成功/跳过/失败统计"""
    total: int
    success: int
    skipped: int
    failed: int
    results: list[BatchAddStudentResult]


def batch_add_students(
    current_user: User,
    students_data: list[dict],
    default_class: str = "",
) -> BatchAddStudentsOutput:
    """批量导入学生 —— 遍历 students_data，校验每条数据，学号为空时自动生成，重复则跳过，最终批量提交"""
    db = _get_db()
    results = []
    success = 0
    skipped = 0
    failed = 0

    try:
        for idx, s in enumerate(students_data):
            # 提取并清理字段值
            name = (s.get("name") or "").strip()
            class_name = (s.get("class_name") or s.get("class_hint") or default_class).strip()
            student_no = (s.get("student_no") or "").strip()

            # 校验：姓名为空则跳过
            if not name:
                failed += 1
                results.append(BatchAddStudentResult(
                    name="", class_name=class_name, student_no="",
                    status="failed", message="姓名为空"
                ))
                continue

            # 校验：班级名称为空则跳过
            if not class_name:
                failed += 1
                results.append(BatchAddStudentResult(
                    name=name, class_name="", student_no="",
                    status="failed", message="班级名称为空，请在导入前填写"
                ))
                continue

            # 学号为空时自动生成：AUTO + 时间戳后6位 + 序号
            if not student_no:
                import time
                student_no = f"AUTO{int(time.time() * 1000) % 1000000:06d}{idx:03d}"

            # 学号重复检查
            existing_no = db.query(Student).filter(Student.student_no == student_no).first()
            if existing_no:
                skipped += 1
                results.append(BatchAddStudentResult(
                    name=name, class_name=class_name, student_no=student_no,
                    status="skipped", message=f"学号 {student_no} 已存在"
                ))
                continue

            # 同班同名检查
            existing_name = (
                db.query(Student)
                .filter(Student.name == name, Student.class_name == class_name)
                .first()
            )
            if existing_name:
                skipped += 1
                results.append(BatchAddStudentResult(
                    name=name, class_name=class_name, student_no=existing_name.student_no,
                    status="skipped", message=f"学生 {name}（{class_name}）已存在"
                ))
                continue

            # 通过校验后，创建学生记录并使用 flush 立即同步到会话
            try:
                student = Student(
                    name=name,
                    class_name=class_name,
                    student_no=student_no,
                    created_by=current_user.id,
                )
                db.add(student)
                db.flush()
                success += 1
                results.append(BatchAddStudentResult(
                    name=name, class_name=class_name, student_no=student_no,
                    status="success", message="导入成功"
                ))
            except Exception as e:
                failed += 1
                results.append(BatchAddStudentResult(
                    name=name, class_name=class_name, student_no=student_no,
                    status="failed", message=str(e)
                ))

        # 全部导入完成后统一提交
        db.commit()
    except Exception:
        # 出现异常时回滚所有变更
        db.rollback()
        raise
    finally:
        db.close()

    return BatchAddStudentsOutput(
        total=len(students_data),
        success=success,
        skipped=skipped,
        failed=failed,
        results=results,
    )
