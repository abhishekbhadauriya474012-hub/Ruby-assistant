"""Integration Tests for API Endpoints"""

import pytest
import pytest_asyncio
import uuid
from httpx import AsyncClient, ASGITransport

from ruby.main import app
from ruby.database.models import User
from ruby.app.auth.service import AuthService


@pytest_asyncio.fixture
async def async_client():
    """Create async test client."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest_asyncio.fixture
async def authenticated_client(async_client, db_session, test_user):
    """Create authenticated test client."""
    auth_service = AuthService(db_session)
    token_response, _ = await auth_service.login(test_user)
    
    async_client.headers["Authorization"] = f"Bearer {token_response.access_token}"
    return async_client


class TestAuthEndpoints:
    """Tests for authentication endpoints."""
    
    @pytest.mark.asyncio
    async def test_register(self, async_client):
        """Test user registration endpoint."""
        response = await async_client.post("/api/v1/auth/register", json={
            "email": "apiuser@example.com",
            "username": "apiuser",
            "password": "password123",
            "full_name": "API User",
        })
        
        assert response.status_code == 201
        data = response.json()
        assert data["email"] == "apiuser@example.com"
        assert data["username"] == "apiuser"
        assert "id" in data
    
    @pytest.mark.asyncio
    async def test_register_duplicate(self, async_client, test_user):
        """Test registration with duplicate username."""
        response = await async_client.post("/api/v1/auth/register", json={
            "email": "different@example.com",
            "username": test_user.username,
            "password": "password123",
        })
        
        assert response.status_code == 409
    
    @pytest.mark.asyncio
    async def test_login(self, async_client, test_user):
        """Test login endpoint."""
        response = await async_client.post("/api/v1/auth/login", json={
            "username": "testuser",
            "password": "testpassword123",
        })
        
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"
    
    @pytest.mark.asyncio
    async def test_login_invalid(self, async_client):
        """Test login with invalid credentials."""
        response = await async_client.post("/api/v1/auth/login", json={
            "username": "testuser",
            "password": "wrongpassword",
        })
        
        assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_refresh_token(self, async_client, test_user, db_session):
        """Test token refresh endpoint."""
        auth_service = AuthService(db_session)
        token_response, _ = await auth_service.login(test_user)
        
        response = await async_client.post("/api/v1/auth/refresh", json={
            "refresh_token": token_response.refresh_token,
        })
        
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["access_token"] != token_response.access_token
    
    @pytest.mark.asyncio
    async def test_get_me(self, authenticated_client, test_user):
        """Test getting current user info."""
        response = await authenticated_client.get("/api/v1/auth/me")
        
        assert response.status_code == 200
        data = response.json()
        assert data["username"] == test_user.username
        assert data["email"] == test_user.email


class TestTaskEndpoints:
    """Tests for task endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_task(self, authenticated_client):
        """Test creating a task via API."""
        response = await authenticated_client.post("/api/v1/tasks", json={
            "title": "API Test Task",
            "description": "Created via API",
            "priority": "high",
        })
        
        assert response.status_code == 201
        data = response.json()
        assert data["title"] == "API Test Task"
        assert data["description"] == "Created via API"
        assert data["priority"] == "high"
        assert data["status"] == "pending"
        assert "id" in data
    
    @pytest.mark.asyncio
    async def test_create_task_idempotent(self, authenticated_client):
        """Test idempotent task creation."""
        response1 = await authenticated_client.post(
            "/api/v1/tasks?idempotency-key=test-key-1",
            json={"title": "Idempotent Task"}
        )
        
        response2 = await authenticated_client.post(
            "/api/v1/tasks?idempotency-key=test-key-1",
            json={"title": "Idempotent Task"}
        )
        
        assert response1.status_code == 201
        assert response2.status_code == 201
        assert response1.json()["id"] == response2.json()["id"]
    
    @pytest.mark.asyncio
    async def test_list_tasks(self, authenticated_client, sample_task):
        """Test listing tasks."""
        response = await authenticated_client.get("/api/v1/tasks")
        
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 1
        assert len(data["tasks"]) >= 1
        assert data["page"] == 1
    
    @pytest.mark.asyncio
    async def test_list_tasks_with_status_filter(self, authenticated_client, sample_task):
        """Test listing tasks with status filter."""
        response = await authenticated_client.get("/api/v1/tasks?status=pending")
        
        assert response.status_code == 200
        data = response.json()
        assert all(t["status"] == "pending" for t in data["tasks"])
    
    @pytest.mark.asyncio
    async def test_get_task(self, authenticated_client, sample_task):
        """Test getting a specific task."""
        response = await authenticated_client.get(f"/api/v1/tasks/{sample_task.id}")
        
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(sample_task.id)
        assert data["title"] == "Test Task"
    
    @pytest.mark.asyncio
    async def test_get_task_not_found(self, authenticated_client):
        """Test getting non-existent task."""
        response = await authenticated_client.get(f"/api/v1/tasks/{uuid.uuid4()}")
        
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_update_task(self, authenticated_client, sample_task):
        """Test updating a task."""
        response = await authenticated_client.patch(f"/api/v1/tasks/{sample_task.id}", json={
            "title": "Updated via API",
            "priority": "low",
        })
        
        assert response.status_code == 200
        data = response.json()
        assert data["title"] == "Updated via API"
        assert data["priority"] == "low"
    
    @pytest.mark.asyncio
    async def test_cancel_task(self, authenticated_client, sample_task):
        """Test cancelling a task."""
        response = await authenticated_client.post(
            f"/api/v1/tasks/{sample_task.id}/cancel",
            json={"reason": "Test cancellation"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "cancelled"
        assert data["cancelled_reason"] == "Test cancellation"
    
    @pytest.mark.asyncio
    async def test_get_task_events(self, authenticated_client, sample_task):
        """Test getting task events."""
        response = await authenticated_client.get(f"/api/v1/tasks/{sample_task.id}/events")
        
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1  # At least the creation event
    
    @pytest.mark.asyncio
    async def test_get_task_budget(self, authenticated_client, sample_task):
        """Test getting task budget status."""
        response = await authenticated_client.get(f"/api/v1/tasks/{sample_task.id}/budget")
        
        assert response.status_code == 200
        data = response.json()
        assert data["task_id"] == str(sample_task.id)
        assert "timeout_seconds" in data
        assert "max_tool_calls" in data
        assert "budget_exceeded" in data


class TestPermissionEndpoints:
    """Tests for permission endpoints."""
    
    @pytest.mark.asyncio
    async def test_check_permission(self, authenticated_client, db_session):
        """Test checking permission."""
        from ruby.database.models import Capability, CapabilityStatus
        
        # Create capability
        capability = Capability(
            name="api.test",
            display_name="API Test",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
        )
        db_session.add(capability)
        await db_session.commit()
        
        response = await authenticated_client.post("/api/v1/permissions/check", json={
            "capability_id": "api.test",
            "action": "answer_only",
        })
        
        assert response.status_code == 200
        data = response.json()
        assert data["decision"] == "allowed"
        assert data["capability_id"] == "api.test"
    
    @pytest.mark.asyncio
    async def test_list_permissions(self, authenticated_client):
        """Test listing permissions."""
        response = await authenticated_client.get("/api/v1/permissions")
        
        assert response.status_code == 200
        data = response.json()
        assert "permissions" in data
        assert "total" in data


class TestCapabilityEndpoints:
    """Tests for capability endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_capabilities(self, authenticated_client):
        """Test listing capabilities."""
        response = await authenticated_client.get("/api/v1/capabilities")
        
        assert response.status_code == 200
        data = response.json()
        assert "capabilities" in data
        assert "total" in data
    
    @pytest.mark.asyncio
    async def test_create_capability_superuser(self, async_client, db_session):
        """Test creating capability as superuser."""
        # Create superuser
        auth_service = AuthService(db_session)
        from ruby.app.auth.models import UserCreate
        superuser_data = UserCreate(
            email="super@example.com",
            username="superuser",
            password="password123",
        )
        superuser = await auth_service.register_user(superuser_data)
        superuser.is_superuser = True
        await db_session.commit()
        
        token_response, _ = await auth_service.login(superuser)
        
        async_client.headers["Authorization"] = f"Bearer {token_response.access_token}"
        
        response = await async_client.post("/api/v1/capabilities", json={
            "name": "superuser.capability",
            "display_name": "Superuser Capability",
            "version": "1.0.0",
        })
        
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "superuser.capability"
    
    @pytest.mark.asyncio
    async def test_create_capability_non_superuser(self, authenticated_client):
        """Test creating capability as non-superuser fails."""
        response = await authenticated_client.post("/api/v1/capabilities", json={
            "name": "user.capability",
            "display_name": "User Capability",
            "version": "1.0.0",
        })
        
        assert response.status_code == 403


class TestDeviceEndpoints:
    """Tests for device endpoints."""
    
    @pytest.mark.asyncio
    async def test_register_device(self, authenticated_client):
        """Test registering a device."""
        response = await authenticated_client.post("/api/v1/devices/register", json={
            "device_id": "api-device-123",
            "name": "API Device",
            "device_type": "desktop",
            "platform": "Windows",
        })
        
        assert response.status_code == 201
        data = response.json()
        assert data["device"]["device_id"] == "api-device-123"
        assert data["device"]["name"] == "API Device"
        assert "auth_token" in data
    
    @pytest.mark.asyncio
    async def test_list_devices(self, authenticated_client):
        """Test listing devices."""
        response = await authenticated_client.get("/api/v1/devices")
        
        assert response.status_code == 200
        data = response.json()
        assert "devices" in data
        assert "total" in data
    
    @pytest.mark.asyncio
    async def test_authenticate_device(self, authenticated_client):
        """Test device authentication."""
        # First register
        reg_response = await authenticated_client.post("/api/v1/devices/register", json={
            "device_id": "auth-api-device",
            "name": "Auth API Device",
            "device_type": "desktop",
        })
        
        auth_token = reg_response.json()["auth_token"]
        
        # Then authenticate
        response = await authenticated_client.post("/api/v1/devices/authenticate", json={
            "device_id": "auth-api-device",
            "auth_token": auth_token,
        })
        
        assert response.status_code == 200
        data = response.json()
        assert data["device_id"] == "auth-api-device"
        assert data["status"] == "online"


class TestMemoryEndpoints:
    """Tests for memory endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_memory(self, authenticated_client):
        """Test creating a memory."""
        response = await authenticated_client.post("/api/v1/memory", json={
            "kind": "durable",
            "source": "user",
            "key": "test.key",
            "value": {"data": "test"},
            "confidence": 90,
        })
        
        assert response.status_code == 201
        data = response.json()
        assert data["key"] == "test.key"
        assert data["value"] == {"data": "test"}
    
    @pytest.mark.asyncio
    async def test_list_memories(self, authenticated_client):
        """Test listing memories."""
        response = await authenticated_client.get("/api/v1/memory")
        
        assert response.status_code == 200
        data = response.json()
        assert "memories" in data
        assert "total" in data
    
    @pytest.mark.asyncio
    async def test_build_context(self, authenticated_client):
        """Test building context."""
        response = await authenticated_client.post("/api/v1/memory/context", json={
            "max_items": 10,
            "min_confidence": 50,
        })
        
        assert response.status_code == 200
        data = response.json()
        assert "system_policy" in data
        assert "memories" in data
        assert "capabilities" in data
        assert "permissions" in data


class TestHealthEndpoints:
    """Tests for health endpoints."""
    
    @pytest.mark.asyncio
    async def test_health_check(self, async_client):
        """Test health check endpoint."""
        response = await async_client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "version" in data
        assert "database" in data
        assert "redis" in data
    
    @pytest.mark.asyncio
    async def test_readiness_check(self, async_client):
        """Test readiness check endpoint."""
        response = await async_client.get("/health/ready")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ready"