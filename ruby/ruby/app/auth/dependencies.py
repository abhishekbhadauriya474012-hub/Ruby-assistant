"""Ruby Authentication - FastAPI Dependencies"""

import uuid
from datetime import datetime, timezone, timezone
from typing import Optional
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from jose import JWTError

from ruby.config.settings import get_settings
from ruby.database.connection import get_db_session
from ruby.core.exceptions import AuthenticationError
from ruby.database.models import User, Session as SessionModel
from ruby.app.auth.service import AuthService


security = HTTPBearer(auto_error=False)


async def get_auth_service(session: AsyncSession = Depends(get_db_session)) -> AuthService:
    """Get the auth service instance."""
    return AuthService(session)


async def get_current_user_optional(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    auth_service: AuthService = Depends(get_auth_service),
) -> Optional[User]:
    """Get current user if authenticated, otherwise return None."""
    if not credentials:
        return None
    
    try:
        payload = auth_service.decode_token(credentials.credentials)
        
        if payload.get("type") != "access":
            return None
        
        user_id = uuid.UUID(payload.get("sub"))
        session_id = uuid.UUID(payload.get("session_id"))
        
        # Verify session
        session = await auth_service.get_session(session_id)
        now = datetime.now(timezone.utc)
        if not session or session.revoked_at or session.expires_at < now:
            return None
        
        # Update last activity
        session.last_activity_at = now
        await auth_service.session.commit()
        
        # Get user
        user = await auth_service.get_user_by_id(user_id)
        if not user or not user.is_active:
            return None
        
        return user
    except (JWTError, ValueError, AttributeError):
        return None


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    auth_service: AuthService = Depends(get_auth_service),
) -> User:
    """Get current authenticated user (required)."""
    user = await get_current_user_optional(request, credentials, auth_service)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return user


async def get_current_superuser(
    current_user: User = Depends(get_current_user),
) -> User:
    """Get current user and verify superuser status."""
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Superuser access required",
        )
    return current_user


def get_optional_user_id(
    current_user: Optional[User] = Depends(get_current_user_optional),
) -> Optional[uuid.UUID]:
    """Get current user ID if authenticated."""
    return current_user.id if current_user else None