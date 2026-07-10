"""
数据库连接模块
- 基于 SQLAlchemy 创建数据库引擎和会话工厂
- 默认使用 SQLite（支持多线程 read，check_same_thread=False）
- get_db() 为 FastAPI 依赖注入提供会话（请求结束时自动关闭）
- Base 为所有 ORM 模型的基类（declarative_base）
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

from backend.config import settings

engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
