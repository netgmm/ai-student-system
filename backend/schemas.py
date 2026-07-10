"""
认证相关 Pydantic 请求/响应模型
- UserRegister：注册请求（用户名 + 密码 + 角色）
- UserLogin：登录请求（用户名 + 密码）
- UserResponse：用户信息响应（id + username + role）
- TokenResponse：登录/注册成功后返回的 JWT Token + 角色信息
"""

from pydantic import BaseModel
from backend.models import UserRole


class UserRegister(BaseModel):
    username: str
    password: str
    role: UserRole


class UserLogin(BaseModel):
    username: str
    password: str


class UserResponse(BaseModel):
    id: str
    username: str
    role: UserRole

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole
    username: str
