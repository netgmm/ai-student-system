"""
应用配置模块
- 使用 pydantic-settings 从 .env 文件自动加载环境变量
- 数据库连接（DATABASE_URL，默认 SQLite）
- JWT 配置（SECRET_KEY 必填无默认值、ALGORITHM=HS256、过期时间）
- OpenAI API 配置（API Key、BaseURL、模型名，支持兼容服务如 DeepSeek）
- 启动时强制校验 SECRET_KEY 非空，防止使用不安全配置
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./student.db"
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()

if not settings.SECRET_KEY:
    raise ValueError(
        "SECRET_KEY is not set. Please set it in .env or as an environment variable."
    )
