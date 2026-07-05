from typing import Optional

from pydantic import BaseModel, Field
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.database import SessionLocal
from backend.models import User, UserRole, Student, Course, Score

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class ListUsersOutput(BaseModel):
    id: str
    username: str
    role: str


class CreateUserInput(BaseModel):
    description: str = "创建新用户（仅管理员可调用）"
    username: str = Field(..., description="用户名")
    password: str = Field(..., description="密码")
    role: str = Field(..., description="角色：admin 或 teacher")


class CreateUserOutput(BaseModel):
    id: str
    username: str
    role: str


class DeleteUserInput(BaseModel):
    description: str = "删除指定用户（仅管理员可调用，禁止删除自己）"
    user_id: str = Field(..., description="要删除的用户 ID（UUID）")


class UpdateUserRoleInput(BaseModel):
    description: str = "修改用户角色（仅管理员可调用）"
    user_id: str = Field(..., description="目标用户 ID（UUID）")
    new_role: str = Field(..., description="新角色：admin 或 teacher")


class AddStudentInput(BaseModel):
    description: str = "新增学生（教师和管理员可用，created_by 自动设为当前用户）"
    name: str = Field(..., description="学生姓名")
    class_name: str = Field(..., description="班级名称")
    student_no: str = Field(..., description="学号（唯一）")


class AddStudentOutput(BaseModel):
    id: str
    name: str
    class_name: str
    student_no: str


class DeleteStudentInput(BaseModel):
    description: str = "删除学生（教师仅能删除自己录入的学生，管理员可删除任意学生）"
    student_id: str = Field(..., description="学生 ID（UUID）")


class QueryScoresInput(BaseModel):
    description: str = (
        "查询学生成绩。可通过 student_name 或 student_id 指定学生。"
        "教师只能查看自己录入的学生的成绩，管理员可查看所有。"
    )
    student_name: Optional[str] = Field(None, description="学生姓名（模糊匹配）")
    student_id: Optional[str] = Field(None, description="学生 ID（UUID）")


class ScoreItem(BaseModel):
    course_name: str
    score: float
    semester: str
    credit: int


class QueryScoresOutput(BaseModel):
    student_id: str
    student_name: str
    class_name: str
    scores: list[ScoreItem]


class AddOrUpdateScoreInput(BaseModel):
    description: str = (
        "录入或更新成绩。仅做数据校验并返回待确认信息，不直接写入数据库。"
        "教师仅能操作自己录入的学生，管理员可操作所有学生。"
    )
    student_id: str = Field(..., description="学生 ID（UUID）")
    course_name: str = Field(..., description="课程名称")
    score: float = Field(..., ge=0, le=100, description="分数（0-100）")
    semester: str = Field(..., description="学期，如 '2025-2026-1'")


class AddOrUpdateScoreOutput(BaseModel):
    need_confirm: bool = True
    data: dict


class GetClassRankInput(BaseModel):
    description: str = "获取班级排名（所有用户均可调用，按平均分降序排列）"
    class_name: str = Field(..., description="班级名称")
    semester: str = Field(..., description="学期，如 '2025-2026-1'")


class RankItem(BaseModel):
    rank: int
    student_id: str
    student_name: str
    average_score: float
    course_count: int


class GetClassRankOutput(BaseModel):
    class_name: str
    semester: str
    rankings: list[RankItem]


class StudentInfo(BaseModel):
    id: str
    name: str
    class_name: str
    student_no: str


class ListStudentsOutput(BaseModel):
    total: int
    students: list[StudentInfo]


class ListClassesOutput(BaseModel):
    classes: list[str]


def _require_admin(user: User):
    if user.role != UserRole.admin:
        raise PermissionError("仅管理员可执行此操作")


def _get_db() -> Session:
    db = SessionLocal()
    try:
        return db
    except Exception:
        db.close()
        raise


def list_users(current_user: User) -> list[ListUsersOutput]:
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
    _require_admin(current_user)
    if role not in (UserRole.admin.value, UserRole.teacher.value):
        raise ValueError(f"无效的角色：{role}，可选值为 admin 或 teacher")

    db = _get_db()
    try:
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
    _require_admin(current_user)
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
    _require_admin(current_user)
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


def add_student(
    current_user: User, name: str, class_name: str, student_no: str
) -> AddStudentOutput:
    db = _get_db()
    try:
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
    db = _get_db()
    try:
        student = db.query(Student).filter(Student.id == student_id).first()
        if not student:
            raise ValueError(f"学生 {student_id} 不存在")

        if current_user.role != UserRole.admin:
            if str(student.created_by) != str(current_user.id):
                raise PermissionError("教师仅能删除自己录入的学生")

        db.query(Score).filter(Score.student_id == student.id).delete()
        db.delete(student)
        db.commit()
        return {"deleted": True, "student_id": student_id}
    finally:
        db.close()


def query_scores(
    current_user: User,
    student_name: Optional[str] = None,
    student_id: Optional[str] = None,
) -> QueryScoresOutput:
    if not student_name and not student_id:
        raise ValueError("请提供 student_name 或 student_id")

    db = _get_db()
    try:
        query = db.query(Student)
        if student_id:
            query = query.filter(Student.id == student_id)
        elif student_name:
            query = query.filter(Student.name.ilike(f"%{student_name}%"))

        if current_user.role != UserRole.admin:
            query = query.filter(Student.created_by == current_user.id)

        student = query.first()
        if not student:
            raise ValueError("未找到匹配的学生记录")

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
    db = _get_db()
    try:
        student = db.query(Student).filter(Student.id == student_id).first()
        if not student:
            raise ValueError(f"学生 {student_id} 不存在")

        if current_user.role != UserRole.admin:
            if str(student.created_by) != str(current_user.id):
                raise PermissionError("教师仅能操作自己录入的学生")

        if not (0 <= score <= 100):
            raise ValueError("分数必须在 0-100 之间")

        course = db.query(Course).filter(Course.name == course_name).first()

        need_create_course = course is None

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
    db = _get_db()
    try:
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


def list_students(
    current_user: User, class_name: Optional[str] = None
) -> ListStudentsOutput:
    db = _get_db()
    try:
        query = db.query(Student)
        if current_user.role != UserRole.admin:
            query = query.filter(Student.created_by == current_user.id)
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
    db = _get_db()
    try:
        query = db.query(Student.class_name)
        if current_user.role != UserRole.admin:
            query = query.filter(Student.created_by == current_user.id)
        rows = query.distinct().order_by(Student.class_name).all()
        return ListClassesOutput(classes=[r[0] for r in rows if r[0]])
    finally:
        db.close()


class BatchStudentInput(BaseModel):
    name: str
    class_name: str
    student_no: str = ""


class BatchAddStudentsInput(BaseModel):
    description: str = "批量导入学生（从图片OCR识别结果导入）"
    students: list[BatchStudentInput]
    default_class: str = ""


class BatchAddStudentResult(BaseModel):
    name: str
    class_name: str
    student_no: str
    status: str
    message: str = ""


class BatchAddStudentsOutput(BaseModel):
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
    db = _get_db()
    results = []
    success = 0
    skipped = 0
    failed = 0

    try:
        for idx, s in enumerate(students_data):
            name = (s.get("name") or "").strip()
            class_name = (s.get("class_name") or s.get("class_hint") or default_class).strip()
            student_no = (s.get("student_no") or "").strip()

            if not name:
                failed += 1
                results.append(BatchAddStudentResult(
                    name="", class_name=class_name, student_no="",
                    status="failed", message="姓名为空"
                ))
                continue

            if not class_name:
                failed += 1
                results.append(BatchAddStudentResult(
                    name=name, class_name="", student_no="",
                    status="failed", message="班级名称为空，请在导入前填写"
                ))
                continue

            if not student_no:
                import time
                student_no = f"AUTO{int(time.time() * 1000) % 1000000:06d}{idx:03d}"

            existing_no = db.query(Student).filter(Student.student_no == student_no).first()
            if existing_no:
                skipped += 1
                results.append(BatchAddStudentResult(
                    name=name, class_name=class_name, student_no=student_no,
                    status="skipped", message=f"学号 {student_no} 已存在"
                ))
                continue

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

        db.commit()
    except Exception:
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
