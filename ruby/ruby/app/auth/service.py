"""Ruby Authentication - Service Layer"""

import uuid
from datetime import datetime, timezone, timezone, timedelta
from typing import Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from jose import jwt, JWTError
from passlib.context import CryptContext

from ruby.config.settings import get_settings
from ruby.core.exceptions import AuthenticationError, ValidationError, ConflictError
from ruby.database.models import User, Session as SessionModel
from ruby.app.auth.models import UserCreate, UserLogin, TokenResponse, UserResponse


# Use argon2 which is more compatible with Python 3.14
pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")


class AuthService:
    """Service for authentication and authorization."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.settings = get_settings()
    
    def hash_password(self, password: str) -> str:
        """Hash a password."""
        return pwd_context.hash(password)
    
    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Verify a password against its hash."""
        return pwd_context.verify(plain_password, hashed_password)
    
    def create_access_token(self, user_id: uuid.UUID, session_id: uuid.UUID) -> str:
        """Create a JWT access token."""
        expire = datetime.now(timezone.utc) + timedelta(minutes=self.settings.auth.access_token_expire_minutes)
        to_encode = {
            "sub": str(user_id),
            "session_id": str(session_id),
            "exp": expire,
            "type": "access"
        }
        return jwt.encode(to_encode, self.settings.auth.secret_key, algorithm=self.settings.auth.algorithm)
    
    def create_refresh_token(self, user_id: uuid.UUID, session_id: uuid.UUID) -> str:
        """Create a JWT refresh token."""
        expire = datetime.now(timezone.utc) + timedelta(days=self.settings.auth.refresh_token_expire_days)
        to_encode = {
            "sub": str(user_id),
            "session_id": str(session_id),
            "exp": expire,
            "type": "refresh"
        }
        return jwt.encode(to_encode, self.settings.auth.secret_key, algorithm=self.settings.auth.algorithm)
    
    def decode_token(self, token: str) -> dict:
        """Decode and validate a JWT token."""
        try:
            payload = jwt.decode(
                token,
                self.settings.auth.secret_key,
                algorithms=[self.settings.auth.algorithm]
            )
            return payload
        except JWTError as e:
            raise AuthenticationError(f"Invalid token: {str(e)}")
    
    async def register_user(self, user_data: UserCreate) -> User:
        """Register a new user."""
        # Check if username exists
        existing = await self.session.execute(
            select(User).where(User.username == user_data.username)
        )
        if existing.scalar_one_or_none():
            raise ConflictError("Username already taken")
        
        # Check if email exists
        existing = await self.session.execute(
            select(User).where(User.email == user_data.email)
        )
        if existing.scalar_one_or_none():
            raise ConflictError("Email already registered")
        
        # Create user
        user = User(
            email=user_data.email,
            username=user_data.username,
            hashed_password=self.hash_password(user_data.password),
            full_name=user_data.full_name,
        )
        
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)
        
        return user
    
    async def authenticate_user(self, username: str, password: str) -> User:
        """Authenticate a user with username and password."""
        result = await self.session.execute(
            select(User).where(User.username == username)
        )
        user = result.scalar_one_or_none()
        
        if not user:
            raise AuthenticationError("Invalid username or password")
        
        if not user.is_active:
            raise AuthenticationError("User account is disabled")
        
        if not self.verify_password(password, user.hashed_password):
            raise AuthenticationError("Invalid username or password")
        
        return user
    
    async def login(
        self,
        user: User,
        device_id: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> Tuple[TokenResponse, SessionModel]:
        """Create a new session and return tokens."""
        session = SessionModel(
            user_id=user.id,
            session_token=self._generate_session_token(),
            refresh_token=self._generate_refresh_token(),
            device_id=device_id,
            ip_address=ip_address,
            user_agent=user_agent,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=self.settings.auth.access_token_expire_minutes),
        )
        
        self.session.add(session)
        
        # Update user last login
        user.last_login_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(session)
        
        access_token = self.create_access_token(user.id, session.id)
        refresh_token = self.create_refresh_token(user.id, session.id)
        
        # Update session with tokens (for validation)
        session.session_token = access_token
        session.refresh_token = refresh_token
        
        await self.session.commit()
        
        token_response = TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=self.settings.auth.access_token_expire_minutes * 60,
        )
        
        return token_response, session
    
    async def refresh_token(self, refresh_token: str) -> TokenResponse:
        """Refresh an access token using a refresh token."""
        payload = self.decode_token(refresh_token)
        
        if payload.get("type") != "refresh":
            raise AuthenticationError("Invalid token type")
        
        session_id = uuid.UUID(payload.get("session_id"))
        user_id = uuid.UUID(payload.get("sub"))
        
        # Verify session exists and is valid
        result = await self.session.execute(
            select(SessionModel).where(
                SessionModel.id == session_id,
                SessionModel.user_id == user_id,
                SessionModel.revoked_at.is_(None),
                SessionModel.expires_at > datetime.now(timezone.utc)
            )
        )
        session = result.scalar_one_or_none()
        
        if not session:
            raise AuthenticationError("Session expired or revoked")
        
        # Create new tokens
        new_access_token = self.create_access_token(user_id, session_id)
        new_refresh_token = self.create_refresh_token(user_id, session_id)
        
        # Update session
        session.session_token = new_access_token
        session.refresh_token = new_refresh_token
        session.expires_at = datetime.now(timezone.utc) + timedelta(minutes=self.settings.auth.access_token_expire_minutes)
        session.last_activity_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        
        return TokenResponse(
            access_token=new_access_token,
            refresh_token=new_refresh_token,
            expires_in=self.settings.auth.access_token_expire_minutes * 60,
        )
    
    async def logout(self, session_id: uuid.UUID, user_id: uuid.UUID) -> None:
        """Revoke a session (logout)."""
        result = await self.session.execute(
            select(SessionModel).where(
                SessionModel.id == session_id,
                SessionModel.user_id == user_id
            )
        )
        session = result.scalar_one_or_none()
        
        if session:
            session.revoked_at = datetime.now(timezone.utc)
            await self.session.commit()
    
    async def get_user_by_id(self, user_id: uuid.UUID) -> Optional[User]:
        """Get user by ID."""
        result = await self.session.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalar_one_or_none()
    
    async def get_session(self, session_id: uuid.UUID) -> Optional[SessionModel]:
        """Get session by ID."""
        result = await self.session.execute(
            select(SessionModel).where(SessionModel.id == session_id)
        )
        return result.scalar_one_or_none()
    
    def _generate_session_token(self) -> str:
        """Generate a secure session token."""
        import secrets
        return secrets.token_urlsafe(32)
    
    def _generate_refresh_token(self) -> str:
        """Generate a secure refresh token."""
        import secrets
        return secrets.token_urlsafe(48)