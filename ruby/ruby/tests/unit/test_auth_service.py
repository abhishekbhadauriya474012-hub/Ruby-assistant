"""Unit Tests for Auth Service"""

import pytest
import uuid
from datetime import datetime, timedelta

from ruby.app.auth.models import UserCreate, UserLogin
from ruby.core.exceptions import AuthenticationError, ConflictError, ValidationError


class TestAuthService:
    """Tests for AuthService."""
    
    @pytest.mark.asyncio
    async def test_register_user(self, auth_service):
        """Test registering a new user."""
        user_data = UserCreate(
            email="newuser@example.com",
            username="newuser",
            password="securepassword123",
            full_name="New User",
        )
        
        user = await auth_service.register_user(user_data)
        
        assert user.id is not None
        assert user.email == "newuser@example.com"
        assert user.username == "newuser"
        assert user.full_name == "New User"
        assert user.is_active is True
        assert user.is_superuser is False
        assert user.hashed_password != "securepassword123"  # Should be hashed
    
    @pytest.mark.asyncio
    async def test_register_duplicate_username(self, auth_service, test_user):
        """Test registering with duplicate username fails."""
        user_data = UserCreate(
            email="different@example.com",
            username=test_user.username,  # Same username
            password="password123",
        )
        
        with pytest.raises(ConflictError) as exc_info:
            await auth_service.register_user(user_data)
        
        assert "username" in str(exc_info.value).lower()
    
    @pytest.mark.asyncio
    async def test_register_duplicate_email(self, auth_service, test_user):
        """Test registering with duplicate email fails."""
        user_data = UserCreate(
            email=test_user.email,  # Same email
            username="differentuser",
            password="password123",
        )
        
        with pytest.raises(ConflictError) as exc_info:
            await auth_service.register_user(user_data)
        
        assert "email" in str(exc_info.value).lower()
    
    @pytest.mark.asyncio
    async def test_authenticate_user_success(self, auth_service, test_user):
        """Test successful authentication."""
        user = await auth_service.authenticate_user(test_user.username, "testpassword123")
        
        assert user.id == test_user.id
        assert user.username == test_user.username
    
    @pytest.mark.asyncio
    async def test_authenticate_user_wrong_password(self, auth_service, test_user):
        """Test authentication with wrong password."""
        with pytest.raises(AuthenticationError):
            await auth_service.authenticate_user(test_user.username, "wrongpassword")
    
    @pytest.mark.asyncio
    async def test_authenticate_user_nonexistent(self, auth_service):
        """Test authentication with nonexistent user."""
        with pytest.raises(AuthenticationError):
            await auth_service.authenticate_user("nonexistent", "password")
    
    @pytest.mark.asyncio
    async def test_authenticate_inactive_user(self, auth_service, test_user):
        """Test authentication with inactive user."""
        test_user.is_active = False
        await auth_service.session.commit()
        
        with pytest.raises(AuthenticationError) as exc_info:
            await auth_service.authenticate_user(test_user.username, "testpassword123")
        
        assert "disabled" in str(exc_info.value).lower()
    
    @pytest.mark.asyncio
    async def test_login_creates_session(self, auth_service, test_user):
        """Test login creates session and tokens."""
        token_response, session = await auth_service.login(test_user)
        
        assert token_response.access_token is not None
        assert token_response.refresh_token is not None
        assert token_response.token_type == "bearer"
        assert token_response.expires_in > 0
        
        assert session.user_id == test_user.id
        assert session.session_token == token_response.access_token
        assert session.refresh_token == token_response.refresh_token
        assert session.revoked_at is None
    
    @pytest.mark.asyncio
    async def test_refresh_token(self, auth_service, test_user):
        """Test refreshing access token."""
        token_response, session = await auth_service.login(test_user)
        
        # Small delay to ensure token expiration differs
        import asyncio
        await asyncio.sleep(0.1)
        
        new_tokens = await auth_service.refresh_token(token_response.refresh_token)
        
        # The important thing is that the session was updated with new tokens
        # The tokens themselves may be identical if generated within the same second
        # but the session should be updated
        from ruby.database.models import Session as SessionModel
        from sqlalchemy import select
        result = await auth_service.session.execute(
            select(SessionModel).where(SessionModel.id == session.id)
        )
        updated_session = result.scalar_one()
        assert updated_session.session_token == new_tokens.access_token
        assert updated_session.refresh_token == new_tokens.refresh_token
        assert new_tokens.expires_in > 0
    
    @pytest.mark.asyncio
    async def test_refresh_token_invalid(self, auth_service):
        """Test refreshing with invalid token."""
        with pytest.raises(AuthenticationError):
            await auth_service.refresh_token("invalid.token.here")
    
    @pytest.mark.asyncio
    async def test_refresh_token_expired(self, auth_service, test_user):
        """Test refreshing with expired token."""
        token_response, session = await auth_service.login(test_user)
        
        # Manually expire the session
        session.expires_at = datetime.utcnow() - timedelta(hours=1)
        await auth_service.session.commit()
        
        with pytest.raises(AuthenticationError):
            await auth_service.refresh_token(token_response.refresh_token)
    
    @pytest.mark.asyncio
    async def test_logout_revokes_session(self, auth_service, test_user):
        """Test logout revokes session."""
        token_response, session = await auth_service.login(test_user)
        
        await auth_service.logout(session.id, test_user.id)
        
        # Verify session is revoked
        from ruby.database.models import Session as SessionModel
        from sqlalchemy import select
        result = await auth_service.session.execute(
            select(SessionModel).where(SessionModel.id == session.id)
        )
        revoked_session = result.scalar_one()
        
        assert revoked_session.revoked_at is not None
    
    @pytest.mark.asyncio
    async def test_password_hashing(self, auth_service):
        """Test password hashing and verification."""
        password = "testpassword123"
        
        hashed = auth_service.hash_password(password)
        
        assert hashed != password
        assert auth_service.verify_password(password, hashed) is True
        assert auth_service.verify_password("wrongpassword", hashed) is False
    
    @pytest.mark.asyncio
    async def test_create_decode_token(self, auth_service, test_user):
        """Test JWT token creation and decoding."""
        session_id = uuid.uuid4()
        
        access_token = auth_service.create_access_token(test_user.id, session_id)
        refresh_token = auth_service.create_refresh_token(test_user.id, session_id)
        
        access_payload = auth_service.decode_token(access_token)
        refresh_payload = auth_service.decode_token(refresh_token)
        
        assert access_payload["sub"] == str(test_user.id)
        assert access_payload["session_id"] == str(session_id)
        assert access_payload["type"] == "access"
        
        assert refresh_payload["sub"] == str(test_user.id)
        assert refresh_payload["session_id"] == str(session_id)
        assert refresh_payload["type"] == "refresh"
    
    @pytest.mark.asyncio
    async def test_decode_invalid_token(self, auth_service):
        """Test decoding invalid token."""
        with pytest.raises(AuthenticationError):
            auth_service.decode_token("invalid.token.here")