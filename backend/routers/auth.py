"""演示用户登录与身份查询。"""

import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_db
from models.user import User
from services.password_service import verify_password

router = APIRouter(prefix="/auth", tags=["身份认证"])
bearer = HTTPBearer(auto_error=False)
TOKEN_LIFETIME_SECONDS = 3600
JWT_ALGORITHM = "HS256"


class LoginRequest(BaseModel):
    username: str
    password: SecretStr


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class CurrentUserResponse(BaseModel):
    id: int
    username: str
    name: str
    role: str


def _jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET_KEY")
    if not secret or len(secret.encode("utf-8")) < 32:
        raise HTTPException(status_code=503, detail="服务端未配置有效的 JWT_SECRET_KEY")
    return secret


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="身份验证失败",
        headers={"WWW-Authenticate": "Bearer"},
    )


@router.post("/login", response_model=TokenResponse, summary="用户登录")
def login(data: LoginRequest, db: Session = Depends(get_db)):
    """校验用户名和密码，签发一小时有效的 Bearer Token。"""
    secret = _jwt_secret()
    user = db.scalar(select(User).where(User.username == data.username))
    if user is None or not user.is_active or not verify_password(
        data.password.get_secret_value(), user.password_hash
    ):
        raise _unauthorized()

    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(user.id), "iat": now, "exp": now + timedelta(seconds=TOKEN_LIFETIME_SECONDS)},
        secret,
        algorithm=JWT_ALGORITHM,
    )
    return TokenResponse(access_token=token, expires_in=TOKEN_LIFETIME_SECONDS)


@router.get("/me", response_model=CurrentUserResponse, summary="查询当前身份")
def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
):
    """从 Token 读取用户 ID，再以数据库中的当前角色和启用状态为准。"""
    if credentials is None:
        raise _unauthorized()
    secret = _jwt_secret()
    try:
        claims = jwt.decode(
            credentials.credentials,
            secret,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "iat", "exp"]},
        )
        user_id = int(claims["sub"])
        if user_id <= 0:
            raise ValueError("Invalid user ID")
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise _unauthorized() from None

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized()
    return user
