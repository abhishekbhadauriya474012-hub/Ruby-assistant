"""Ruby Authentication Module"""

from .models import (
    UserCreate,
    UserLogin,
    TokenResponse,
    RefreshTokenRequest,
    UserResponse,
    UserUpdate,
)
from .service import AuthService
from .dependencies import (
    get_current_user,
    get_current_user_optional,
    get_current_superuser,
    get_auth_service,
)
from .router import router

__all__ = [
    "UserCreate",
    "UserLogin",
    "TokenResponse",
    "RefreshTokenRequest",
    "UserResponse",
    "UserUpdate",
    "AuthService",
    "get_current_user",
    "get_current_user_optional",
    "get_current_superuser",
    "get_auth_service",
    "router",
]