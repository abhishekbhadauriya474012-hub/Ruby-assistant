"""Unit Tests for Permission Service"""

import pytest
import uuid
from datetime import datetime, timedelta, timezone

from ruby.app.permissions.models import (
    PermissionCheckRequest,
    PermissionGrantRequest,
    PermissionAction,
    PermissionScope,
    PermissionDecision,
)
from ruby.database.models import Capability, CapabilityStatus, PermissionAction as DBPermissionAction, PermissionDecision as DBPermissionDecision
from ruby.core.exceptions import PermissionError, NotFoundError


class TestPermissionService:
    """Tests for PermissionService."""
    
    @pytest.mark.asyncio
    async def test_check_permission_default_allow(self, permission_service, test_user):
        """Test default allow for answer_only action."""
        # Create a capability
        capability = Capability(
            name="test.capability",
            display_name="Test Capability",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
            risk_level="low",
        )
        permission_service.session.add(capability)
        await permission_service.session.commit()
        
        request = PermissionCheckRequest(
            capability_id="test.capability",
            action=PermissionAction.ANSWER_ONLY,
        )
        
        response = await permission_service.check_permission(test_user.id, request)
        
        assert response.decision == PermissionDecision.ALLOWED
        assert response.requires_confirmation is False
    
    @pytest.mark.asyncio
    async def test_check_permission_default_deny_external(self, permission_service, test_user):
        """Test default requires confirmation for external_action."""
        capability = Capability(
            name="test.external",
            display_name="External Capability",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
            risk_level="high",
        )
        permission_service.session.add(capability)
        await permission_service.session.commit()
        
        request = PermissionCheckRequest(
            capability_id="test.external",
            action=PermissionAction.EXTERNAL_ACTION,
        )
        
        response = await permission_service.check_permission(test_user.id, request)
        
        # Default policy requires confirmation for external_action
        assert response.decision == PermissionDecision.REQUIRES_CONFIRMATION
        assert response.requires_confirmation is True
    
    @pytest.mark.asyncio
    async def test_check_permission_explicit_grant(self, permission_service, test_user):
        """Test explicit permission grant."""
        capability = Capability(
            name="test.grant",
            display_name="Grant Test",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
        )
        permission_service.session.add(capability)
        await permission_service.session.commit()
        
        # Grant permission
        grant_request = PermissionGrantRequest(
            capability_id="test.grant",
            action=PermissionAction.EXTERNAL_ACTION,
            decision=PermissionDecision.ALLOWED,
        )
        await permission_service.grant_permission(test_user.id, grant_request)
        
        # Check permission
        request = PermissionCheckRequest(
            capability_id="test.grant",
            action=PermissionAction.EXTERNAL_ACTION,
        )
        
        response = await permission_service.check_permission(test_user.id, request)
        
        assert response.decision == PermissionDecision.ALLOWED
    
    @pytest.mark.asyncio
    async def test_check_permission_requires_confirmation(self, permission_service, test_user):
        """Test permission requiring confirmation."""
        capability = Capability(
            name="test.confirm",
            display_name="Confirm Test",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
        )
        permission_service.session.add(capability)
        await permission_service.session.commit()
        
        # Grant with requires_confirmation
        grant_request = PermissionGrantRequest(
            capability_id="test.confirm",
            action=PermissionAction.EXTERNAL_ACTION,
            decision=PermissionDecision.REQUIRES_CONFIRMATION,
        )
        await permission_service.grant_permission(test_user.id, grant_request)
        
        request = PermissionCheckRequest(
            capability_id="test.confirm",
            action=PermissionAction.EXTERNAL_ACTION,
        )
        
        response = await permission_service.check_permission(test_user.id, request)
        
        assert response.decision == PermissionDecision.REQUIRES_CONFIRMATION
        assert response.requires_confirmation is True
    
    @pytest.mark.asyncio
    @pytest.mark.asyncio
    async def test_check_permission_expired(self, permission_service, test_user):
        """Test expired permission."""
        capability = Capability(
            name="test.expired",
            display_name="Expired Test",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
        )
        permission_service.session.add(capability)
        await permission_service.session.commit()
        
        # Grant with past expiration
        grant_request = PermissionGrantRequest(
            capability_id="test.expired",
            action=PermissionAction.EXTERNAL_ACTION,
            decision=PermissionDecision.ALLOWED,
            expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
        )
        await permission_service.grant_permission(test_user.id, grant_request)
        
        request = PermissionCheckRequest(
            capability_id="test.expired",
            action=PermissionAction.EXTERNAL_ACTION,
        )
        
        response = await permission_service.check_permission(test_user.id, request)
        
        # Should fall back to default (requires confirmation for external_action)
        assert response.decision == PermissionDecision.REQUIRES_CONFIRMATION
    
    @pytest.mark.asyncio
    async def test_check_permission_capability_not_found(self, permission_service, test_user):
        """Test permission check for non-existent capability."""
        request = PermissionCheckRequest(
            capability_id="nonexistent.capability",
            action=PermissionAction.ANSWER_ONLY,
        )
        
        with pytest.raises(PermissionError) as exc_info:
            await permission_service.check_permission(test_user.id, request)
        
        assert exc_info.value.code == "PERMISSION_ERROR"
        assert "not found" in str(exc_info.value).lower()
    
    @pytest.mark.asyncio
    async def test_check_permission_inactive_capability(self, permission_service, test_user):
        """Test permission check for inactive capability."""
        capability = Capability(
            name="test.inactive",
            display_name="Inactive Test",
            version="1.0.0",
            status=CapabilityStatus.INACTIVE,
        )
        permission_service.session.add(capability)
        await permission_service.session.commit()
        
        request = PermissionCheckRequest(
            capability_id="test.inactive",
            action=PermissionAction.ANSWER_ONLY,
        )
        
        with pytest.raises(PermissionError):
            await permission_service.check_permission(test_user.id, request)
    
    @pytest.mark.asyncio
    async def test_grant_and_revoke_permission(self, permission_service, test_user):
        """Test granting and revoking permission."""
        capability = Capability(
            name="test.revoke",
            display_name="Revoke Test",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
        )
        permission_service.session.add(capability)
        await permission_service.session.commit()
        
        # Grant
        grant_request = PermissionGrantRequest(
            capability_id="test.revoke",
            action=PermissionAction.EXTERNAL_ACTION,
            decision=PermissionDecision.ALLOWED,
        )
        granted = await permission_service.grant_permission(test_user.id, grant_request)
        
        assert granted.decision == PermissionDecision.ALLOWED
        
        # Revoke
        success = await permission_service.revoke_permission(
            test_user.id,
            "test.revoke",
            PermissionAction.EXTERNAL_ACTION,
        )
        
        assert success is True
        
        # Check it's revoked (falls back to default policy)
        request = PermissionCheckRequest(
            capability_id="test.revoke",
            action=PermissionAction.EXTERNAL_ACTION,
        )
        response = await permission_service.check_permission(test_user.id, request)
        
        # After revoke, falls back to default policy (requires confirmation for external_action)
        assert response.decision == PermissionDecision.REQUIRES_CONFIRMATION
    
    @pytest.mark.asyncio
    async def test_list_permissions(self, permission_service, test_user):
        """Test listing permissions."""
        capability = Capability(
            name="test.list",
            display_name="List Test",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
        )
        permission_service.session.add(capability)
        await permission_service.session.commit()
        
        grant_request = PermissionGrantRequest(
            capability_id="test.list",
            action=PermissionAction.READ_ONLY,
            decision=PermissionDecision.ALLOWED,
        )
        await permission_service.grant_permission(test_user.id, grant_request)
        
        result = await permission_service.list_permissions(test_user.id)
        
        assert result.total >= 1
        assert any(p.capability_id == "test.list" for p in result.permissions)
    
    @pytest.mark.asyncio
    async def test_global_scope_permission(self, permission_service, test_user):
        """Test global scope permission applies to all scopes."""
        capability = Capability(
            name="test.global",
            display_name="Global Test",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
        )
        permission_service.session.add(capability)
        await permission_service.session.commit()
        
        # Grant global permission
        grant_request = PermissionGrantRequest(
            capability_id="test.global",
            action=PermissionAction.EXTERNAL_ACTION,
            scope=PermissionScope.GLOBAL,
            decision=PermissionDecision.ALLOWED,
        )
        await permission_service.grant_permission(test_user.id, grant_request)
        
        # Check with task scope
        request = PermissionCheckRequest(
            capability_id="test.global",
            action=PermissionAction.EXTERNAL_ACTION,
            scope=PermissionScope.TASK,
            scope_id="task-123",
        )
        
        response = await permission_service.check_permission(test_user.id, request)
        
        assert response.decision == PermissionDecision.ALLOWED