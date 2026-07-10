"""
数据库模型定义模块（ORM 层）
- 4 张核心表：
  User（用户）   —— username/role(admin|teacher)/password_hash
  Student（学生） —— name/class_name/student_no/created_by
  Course（课程）  —— name/credit
  Score（成绩）   —— student_id/course_id/score/semester/created_by
- 所有主键使用 UUID(v4) 字符串
- 权限溯源：Student 和 Score 通过 created_by 外键关联创建者
- 级联关系：User → Student / User → Score（可查询用户创建的所有学生和成绩）
"""

import uuid
import enum
from datetime import datetime, timezone

from sqlalchemy import Column, String, Integer, Float, DateTime, ForeignKey, Enum
from sqlalchemy.orm import relationship

from backend.database import Base


# 用户角色枚举：admin（管理员）、teacher（教师）
class UserRole(str, enum.Enum):
    admin = "admin"
    teacher = "teacher"


# 用户表（users）：系统用户，包含管理员和教师两种角色
#   主键：id（UUID v4 字符串）
#   唯一索引：username（用户名，不可重复）
#   角色控制：role 枚举字段（admin / teacher）
#   安全字段：password_hash 存储散列后的密码
#   审计字段：created_at（UTC 时间戳）
#   关联关系：students → 该用户创建的所有学生，scores → 该用户录入的所有成绩
class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(String(128), nullable=False)
    role = Column(Enum(UserRole), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    students = relationship("Student", back_populates="creator")
    scores = relationship("Score", back_populates="creator")


# 学生表（students）：存储学生基本信息
#   主键：id（UUID v4 字符串）
#   唯一索引：student_no（学号，不可重复）
#   业务字段：name（姓名）、class_name（班级名称）
#   溯源字段：created_by → User.id（外键，记录创建该学生记录的用户，不可为空）
#   审计字段：created_at（UTC 时间戳）
#   关联关系：creator → 创建者用户对象，scores → 该学生的所有成绩记录
class Student(Base):
    __tablename__ = "students"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(50), nullable=False)
    class_name = Column(String(50), nullable=False)
    student_no = Column(String(30), unique=True, nullable=False, index=True)
    created_by = Column(String(36), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    creator = relationship("User", back_populates="students")
    scores = relationship("Score", back_populates="student")


# 课程表（courses）：存储课程信息
#   主键：id（UUID v4 字符串）
#   唯一约束：name（课程名称，不可重复）
#   业务字段：credit（学分，整数类型）
#   关联关系：scores → 该课程的所有成绩记录
class Course(Base):
    __tablename__ = "courses"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(100), unique=True, nullable=False)
    credit = Column(Integer, nullable=False)

    scores = relationship("Score", back_populates="course")


# 成绩表（scores）：存储学生各课程的成绩记录
#   主键：id（UUID v4 字符串）
#   外键约束：
#     student_id → Student.id（关联学生，不可为空）
#     course_id → Course.id（关联课程，不可为空）
#     created_by → User.id（关联录入用户，不可为空）
#   业务字段：
#     score（分数，Float 类型，取值范围 0-100）
#     semester（学期，字符串标识，如 "2024-2025-1"）
#   审计字段：created_at（UTC 时间戳）
#   关联关系：
#     student → 所属学生对象（back_populates "scores"）
#     course → 所属课程对象（back_populates "scores"）
#     creator → 录入者用户对象（back_populates "scores"）
#   权限溯源：通过 created_by 外键可追溯到哪位用户录入了该成绩
class Score(Base):
    __tablename__ = "scores"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    student_id = Column(String(36), ForeignKey("students.id"), nullable=False)
    course_id = Column(String(36), ForeignKey("courses.id"), nullable=False)
    score = Column(Float, nullable=False)
    semester = Column(String(20), nullable=False)
    created_by = Column(String(36), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    student = relationship("Student", back_populates="scores")
    course = relationship("Course", back_populates="scores")
    creator = relationship("User", back_populates="scores")
