"""Pytest Configuration and Fixtures"""

import pytest
import pytest_asyncio
import asyncio
from typing import AsyncGenerator
from uuid import uuid4
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool

from ruby.config.settings import get_settings
from ruby.database.models import Base, User, Task, TaskStatus, TaskPriority
from ruby.database.connection import DatabaseManager
from ruby.app.auth.service import AuthService
from ruby.app.tasks.service import TaskService
from ruby.app.permissions.service import PermissionService
from ruby.app.capabilities.service import CapabilityService
from ruby.app.devices.service import DeviceService
from ruby.app.memory.service import MemoryService
from ruby.app.events.service import EventService
from ruby.app.notifications.service import NotificationService
from ruby.app.tools.service import ToolService, ToolExecutionService

# Test database URL (uses separate test database)
TEST_DATABASE_URL = "postgresql+asyncpg://ruby:ruby_dev_password@localhost:5432/ruby"


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session")
async def test_engine():
    """Create test database engine."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        poolclass=NullPool,
        echo=False,
    )
    
    # Create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield engine
    
    # Cleanup
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create a database session for each test."""
    async_session = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    
    async with async_session() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def test_user(db_session: AsyncSession) -> User:
    """Create a test user with unique username."""
    auth_service = AuthService(db_session)
    from ruby.app.auth.models import UserCreate
    import uuid
    unique_id = uuid.uuid4().hex[:8]
    user_data = UserCreate(
        email=f"test_{unique_id}@example.com",
        username=f"testuser_{unique_id}",
        password="testpassword123",
        full_name="Test User"
    )
    user = await auth_service.register_user(user_data)
    return user


@pytest_asyncio.fixture
async def test_user2(db_session: AsyncSession) -> User:
    """Create a second test user with unique username."""
    auth_service = AuthService(db_session)
    from ruby.app.auth.models import UserCreate
    import uuid
    unique_id = uuid.uuid4().hex[:8]
    user_data = UserCreate(
        email=f"test2_{unique_id}@example.com",
        username=f"testuser2_{unique_id}",
        password="testpassword123",
        full_name="Test User 2"
    )
    user = await auth_service.register_user(user_data)
    return user


@pytest_asyncio.fixture
def auth_service(db_session: AsyncSession) -> AuthService:
    """Get auth service instance."""
    return AuthService(db_session)


@pytest_asyncio.fixture
def task_service(db_session: AsyncSession) -> TaskService:
    """Get task service instance."""
    return TaskService(db_session)


@pytest_asyncio.fixture
def permission_service(db_session: AsyncSession) -> PermissionService:
    """Get permission service instance."""
    return PermissionService(db_session)


@pytest_asyncio.fixture
def capability_service(db_session: AsyncSession) -> CapabilityService:
    """Get capability service instance."""
    return CapabilityService(db_session)

@pytest_asyncio.fixture
def tool_service(db_session: AsyncSession) -> ToolService:
    """Get tool service instance."""
    return ToolService(db_session)


@pytest_asyncio.fixture
def tool_execution_service(db_session: AsyncSession) -> ToolExecutionService:
    """Get tool execution service instance."""
    return ToolExecutionService(db_session)

@pytest_asyncio.fixture
def device_service(db_session: AsyncSession) -> DeviceService:
    """Get device service instance."""
    return DeviceService(db_session)


@pytest_asyncio.fixture
def memory_service(db_session: AsyncSession) -> MemoryService:
    """Get memory service instance."""
    return MemoryService(db_session)


@pytest_asyncio.fixture
def event_service(db_session: AsyncSession) -> EventService:
    """Get event service instance."""
    return EventService(db_session)


@pytest_asyncio.fixture
def notification_service(db_session: AsyncSession) -> NotificationService:
    """Get notification service instance."""
    return NotificationService(db_session)


@pytest_asyncio.fixture
async def sample_task(db_session: AsyncSession, test_user: User):
    """Create a sample task."""
    task = Task(
        user_id=test_user.id,
        title="Test Task",
        description="A test task",
        status=TaskStatus.PENDING,
        priority=TaskPriority.NORMAL,
        timeout_seconds=300,
        max_retries=3,
        max_tool_calls=50,
        max_token_budget=100000,
        max_result_size_bytes=1048576,
    )
    db_session.add(task)
    await db_session.commit()
    await db_session.refresh(task)
    return task


# Override settings for testing
@pytest.fixture(autouse=True)
def override_settings(monkeypatch):
    """Override settings for testing."""
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("AUTH_SECRET_KEY", "test-secret-key-for-testing-only")
    monkeypatch.setenv("REDIS_HOST", "localhost")
    monkeypatch.setenv("REDIS_PORT", "6379")