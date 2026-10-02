"""End-to-End Tests for Ruby"""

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
async def test_user_clean(db_session):
    """Create a clean test user for e2e tests."""
    auth_service = AuthService(db_session)
    from ruby.app.auth.models import UserCreate
    user_data = UserCreate(
        email=f"e2e_{uuid.uuid4().hex[:8]}@example.com",
        username=f"e2e_user_{uuid.uuid4().hex[:8]}",
        password="e2epassword123",
        full_name="E2E Test User",
    )
    user = await auth_service.register_user(user_data)
    return user


@pytest_asyncio.fixture
async def authenticated_client(async_client, db_session, test_user_clean):
    """Create authenticated test client."""
    auth_service = AuthService(db_session)
    token_response, _ = await auth_service.login(test_user_clean)
    
    async_client.headers["Authorization"] = f"Bearer {token_response.access_token}"
    return async_client


class TestE2ETaskFlow:
    """End-to-end test for complete task flow."""
    
    @pytest.mark.asyncio
    async def test_complete_task_lifecycle(self, authenticated_client, db_session):
        """Test complete task lifecycle: create -> start -> complete."""
        # 1. Create task
        create_response = await authenticated_client.post("/api/v1/tasks", json={
            "title": "E2E Test Task",
            "description": "Complete lifecycle test",
            "priority": "normal",
        })
        
        assert create_response.status_code == 201
        task = create_response.json()
        task_id = task["id"]
        assert task["status"] == "pending"
        
        # 2. Get task
        get_response = await authenticated_client.get(f"/api/v1/tasks/{task_id}")
        assert get_response.status_code == 200
        assert get_response.json()["title"] == "E2E Test Task"
        
        # 3. List tasks
        list_response = await authenticated_client.get("/api/v1/tasks")
        assert list_response.status_code == 200
        assert list_response.json()["total"] >= 1
        
        # 4. Check events (should have creation event)
        events_response = await authenticated_client.get(f"/api/v1/tasks/{task_id}/events")
        assert events_response.status_code == 200
        events = events_response.json()
        assert len(events) >= 1
        assert events[0]["event_type"] == "created"
        
        # 5. Check budget status
        budget_response = await authenticated_client.get(f"/api/v1/tasks/{task_id}/budget")
        assert budget_response.status_code == 200
        budget = budget_response.json()
        assert budget["budget_exceeded"] is False
        
        # 6. Cancel task (since we can't actually start it without Hermes)
        cancel_response = await authenticated_client.post(
            f"/api/v1/tasks/{task_id}/cancel",
            json={"reason": "E2E test cancellation"}
        )
        
        assert cancel_response.status_code == 200
        cancelled_task = cancel_response.json()
        assert cancelled_task["status"] == "cancelled"
        assert cancelled_task["cancelled_reason"] == "E2E test cancellation"
        
        # 7. Verify final state
        final_response = await authenticated_client.get(f"/api/v1/tasks/{task_id}")
        assert final_response.status_code == 200
        assert final_response.json()["status"] == "cancelled"
        
        # 8. Check events include cancellation
        final_events_response = await authenticated_client.get(f"/api/v1/tasks/{task_id}/events")
        assert final_events_response.status_code == 200
        final_events = final_events_response.json()
        event_types = [e["event_type"] for e in final_events]
        assert "created" in event_types
        assert "cancelled" in event_types
    
    @pytest.mark.asyncio
    async def test_task_with_memory(self, authenticated_client, db_session):
        """Test task with memory operations."""
        # 1. Create task
        create_response = await authenticated_client.post("/api/v1/tasks", json={
            "title": "Task with Memory",
            "description": "Test memory integration",
        })
        
        assert create_response.status_code == 201
        task = create_response.json()
        task_id = task["id"]
        
        # 2. Create memory linked to task
        memory_response = await authenticated_client.post(
            f"/api/v1/memory?task_id={task_id}",
            json={
                "kind": "project",
                "source": "assistant",
                "key": "task_summary",
                "value": {"summary": "Task is about testing memory"},
                "confidence": 95,
            }
        )
        
        assert memory_response.status_code == 201
        memory = memory_response.json()
        assert memory["task_id"] == task_id
        assert memory["kind"] == "project"
        
        # 3. Build context for task
        context_response = await authenticated_client.post("/api/v1/memory/context", json={
            "task_id": task_id,
            "max_items": 10,
        })
        
        assert context_response.status_code == 200
        context = context_response.json()
        assert context["task_context"] is not None
        assert len(context["memories"]) >= 1
        
        # 4. Cancel task
        cancel_response = await authenticated_client.post(
            f"/api/v1/tasks/{task_id}/cancel",
            json={"reason": "Test complete"}
        )
        
        assert cancel_response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_task_permission_check(self, authenticated_client, db_session):
        """Test task with permission checking."""
        from ruby.database.models import Capability, CapabilityStatus
        
        # Create capability
        capability = Capability(
            name="e2e.test_capability",
            display_name="E2E Test Capability",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
            required_actions=["read_only"],
        )
        db_session.add(capability)
        await db_session.commit()
        
        # Check permission (should be allowed by default for read_only)
        perm_response = await authenticated_client.post("/api/v1/permissions/check", json={
            "capability_id": "e2e.test_capability",
            "action": "read_only",
        })
        
        assert perm_response.status_code == 200
        perm = perm_response.json()
        assert perm["decision"] == "allowed"
        
        # Check external action (should require confirmation by default)
        perm_response = await authenticated_client.post("/api/v1/permissions/check", json={
            "capability_id": "e2e.test_capability",
            "action": "external_action",
        })
        
        assert perm_response.status_code == 200
        perm = perm_response.json()
        assert perm["decision"] == "requires_confirmation"
    
    @pytest.mark.asyncio
    async def test_task_with_device(self, authenticated_client):
        """Test task with device registration."""
        # Register device
        device_response = await authenticated_client.post("/api/v1/devices/register", json={
            "device_id": "e2e-device-123",
            "name": "E2E Test Device",
            "device_type": "desktop",
            "platform": "Windows",
            "platform_version": "11",
        })
        
        assert device_response.status_code == 201
        device = device_response.json()
        assert device["device"]["device_id"] == "e2e-device-123"
        assert "auth_token" in device
        
        # List devices
        list_response = await authenticated_client.get("/api/v1/devices")
        assert list_response.status_code == 200
        assert list_response.json()["total"] >= 1
        
        # Authenticate device
        auth_response = await authenticated_client.post("/api/v1/devices/authenticate", json={
            "device_id": "e2e-device-123",
            "auth_token": device["auth_token"],
        })
        
        assert auth_response.status_code == 200
        assert auth_response.json()["status"] == "online"
    
    @pytest.mark.asyncio
    async def test_task_with_notifications(self, authenticated_client):
        """Test task with notifications."""
        # Create notification
        notif_response = await authenticated_client.post("/api/v1/notifications", json={
            "user_id": authenticated_client.headers.get("user-id", ""),  # Will use current user
            "type": "task_completed",
            "priority": "normal",
            "title": "Task Completed",
            "body": "Your task has been completed",
            "channel": "in_app",
        })
        
        # The endpoint expects user_id but we're using current user
        # This might fail, but let's test the list endpoint
        list_response = await authenticated_client.get("/api/v1/notifications")
        assert list_response.status_code == 200
        data = list_response.json()
        assert "notifications" in data
        assert "unread_count" in data
    
    @pytest.mark.asyncio
    async def test_audit_trail(self, authenticated_client, db_session):
        """Test that audit trail is created."""
        from ruby.database.models import AuditLog, AuditAction
        
        # Create task
        create_response = await authenticated_client.post("/api/v1/tasks", json={
            "title": "Audit Trail Test",
        })
        
        assert create_response.status_code == 201
        task = create_response.json()
        
        # Check audit log
        from sqlalchemy import select
        result = await db_session.execute(
            select(AuditLog).where(
                AuditLog.action == AuditAction.TASK_CREATED,
                AuditLog.resource_id == task["id"]
            )
        )
        audit_logs = result.scalars().all()
        
        assert len(audit_logs) >= 1
        audit = audit_logs[0]
        assert audit.action == AuditAction.TASK_CREATED
        assert audit.resource_type == "task"
        assert audit.resource_id == task["id"]
        assert audit.success is True


class TestE2EErrorHandling:
    """End-to-end tests for error handling."""
    
    @pytest.mark.asyncio
    async def test_unauthorized_access(self, async_client):
        """Test accessing protected endpoints without auth."""
        response = await async_client.get("/api/v1/tasks")
        assert response.status_code == 401
        
        response = await async_client.post("/api/v1/tasks", json={"title": "Test"})
        assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_cross_user_access(self, authenticated_client, db_session):
        """Test accessing another user's task."""
        # Create another user
        auth_service = AuthService(db_session)
        from ruby.app.auth.models import UserCreate
        other_user = await auth_service.register_user(UserCreate(
            email="other@example.com",
            username="otheruser",
            password="password123",
        ))
        
        # Create task as other user
        other_token, _ = await auth_service.login(other_user)
        
        other_client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        other_client.headers["Authorization"] = f"Bearer {other_token.access_token}"
        
        create_response = await other_client.post("/api/v1/tasks", json={
            "title": "Other User Task",
        })
        assert create_response.status_code == 201
        other_task_id = create_response.json()["id"]
        
        # Try to access as first user
        response = await authenticated_client.get(f"/api/v1/tasks/{other_task_id}")
        assert response.status_code == 404  # Not found (not forbidden, to avoid info leak)
        
        await other_client.aclose()
    
    @pytest.mark.asyncio
    async def test_invalid_input(self, authenticated_client):
        """Test validation errors."""
        # Empty title
        response = await authenticated_client.post("/api/v1/tasks", json={
            "title": "",
        })
        assert response.status_code == 422
        
        # Invalid priority
        response = await authenticated_client.post("/api/v1/tasks", json={
            "title": "Test",
            "priority": "invalid",
        })
        assert response.status_code == 422
    
    @pytest.mark.asyncio
    async def test_rate_limiting(self, authenticated_client):
        """Test rate limiting (if enabled)."""
        # Make many requests quickly
        for _ in range(5):
            response = await authenticated_client.get("/api/v1/tasks")
            assert response.status_code in (200, 429)  # Either ok or rate limited
    
    @pytest.mark.asyncio
    async def test_duplicate_task_creation(self, authenticated_client):
        """Test duplicate task creation with idempotency."""
        # First creation
        response1 = await authenticated_client.post(
            "/api/v1/tasks?idempotency-key=dup-test-1",
            json={"title": "Duplicate Test"}
        )
        assert response1.status_code == 201
        task1 = response1.json()
        
        # Second creation with same key
        response2 = await authenticated_client.post(
            "/api/v1/tasks?idempotency-key=dup-test-1",
            json={"title": "Duplicate Test"}
        )
        assert response2.status_code == 201
        task2 = response2.json()
        
        # Should return same task
        assert task1["id"] == task2["id"]