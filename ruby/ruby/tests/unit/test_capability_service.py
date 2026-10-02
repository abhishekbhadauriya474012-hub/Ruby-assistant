"""Unit Tests for Capability Service"""

import pytest
import uuid
from datetime import datetime

from ruby.app.capabilities.models import (
    CapabilityCreate,
    CapabilityUpdate,
    CapabilityStatus,
    CapabilityRiskLevel,
    CapabilityHealthCheck,
    CapabilityHealth,
)
from ruby.database.models import Capability as DBCapability
from ruby.core.exceptions import CapabilityNotFoundError, CapabilityError, ConflictError, ValidationError


class TestCapabilityService:
    """Tests for CapabilityService."""
    
    @pytest.mark.asyncio
    async def test_register_capability(self, capability_service):
        """Test registering a new capability."""
        capability_data = CapabilityCreate(
            name="test.new_capability",
            display_name="New Capability",
            version="1.0.0",
            description="A test capability",
            status=CapabilityStatus.ACTIVE,
            required_actions=["read_only"],
            required_scopes=["user"],
            requires_credentials=False,
            risk_level=CapabilityRiskLevel.LOW,
            tags=["test"],
        )
        
        capability = await capability_service.register_capability(capability_data)
        
        assert capability.id is not None
        assert capability.name == "test.new_capability"
        assert capability.display_name == "New Capability"
        assert capability.version == "1.0.0"
        assert capability.status == CapabilityStatus.ACTIVE
        assert capability.risk_level == CapabilityRiskLevel.LOW
        assert capability.health_status == "unknown"
    
    @pytest.mark.asyncio
    async def test_register_duplicate_capability(self, capability_service):
        """Test registering duplicate capability fails."""
        capability_data = CapabilityCreate(
            name="test.duplicate",
            display_name="Duplicate",
            version="1.0.0",
        )
        
        await capability_service.register_capability(capability_data)
        
        with pytest.raises(ConflictError):
            await capability_service.register_capability(capability_data)
    
    @pytest.mark.asyncio
    async def test_get_capability(self, capability_service):
        """Test getting a capability by name."""
        capability_data = CapabilityCreate(
            name="test.get",
            display_name="Get Test",
            version="1.0.0",
        )
        
        created = await capability_service.register_capability(capability_data)
        capability = await capability_service.get_capability("test.get")
        
        assert capability.id == created.id
        assert capability.name == "test.get"
    
    @pytest.mark.asyncio
    async def test_get_capability_not_found(self, capability_service):
        """Test getting non-existent capability."""
        with pytest.raises(CapabilityNotFoundError):
            await capability_service.get_capability("nonexistent.capability")
    
    @pytest.mark.asyncio
    async def test_update_capability(self, capability_service):
        """Test updating a capability."""
        capability_data = CapabilityCreate(
            name="test.update",
            display_name="Update Test",
            version="1.0.0",
        )
        
        created = await capability_service.register_capability(capability_data)
        
        update_data = CapabilityUpdate(
            display_name="Updated Name",
            version="2.0.0",
            description="Updated description",
            status=CapabilityStatus.MAINTENANCE,
            risk_level=CapabilityRiskLevel.HIGH,
        )
        
        updated = await capability_service.update_capability("test.update", update_data)
        
        assert updated.display_name == "Updated Name"
        assert updated.version == "2.0.0"
        assert updated.description == "Updated description"
        assert updated.status == CapabilityStatus.MAINTENANCE
        assert updated.risk_level == CapabilityRiskLevel.HIGH
    
    @pytest.mark.asyncio
    async def test_list_capabilities(self, capability_service):
        """Test listing capabilities."""
        for i in range(3):
            capability_data = CapabilityCreate(
                name=f"test.list_{i}",
                display_name=f"List Test {i}",
                version="1.0.0",
                status=CapabilityStatus.ACTIVE,
                risk_level=CapabilityRiskLevel.LOW,
            )
            await capability_service.register_capability(capability_data)
        
        result = await capability_service.list_capabilities(page=1, page_size=10)
        
        assert result.total >= 3
        assert len(result.capabilities) >= 3
    
    @pytest.mark.asyncio
    async def test_list_capabilities_with_filters(self, capability_service):
        """Test listing capabilities with filters."""
        capability_data = CapabilityCreate(
            name="test.filter",
            display_name="Filter Test",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
            risk_level=CapabilityRiskLevel.HIGH,
            tags=["important"],
        )
        await capability_service.register_capability(capability_data)
        
        # Filter by status
        result = await capability_service.list_capabilities(status=CapabilityStatus.ACTIVE)
        assert all(c.status == CapabilityStatus.ACTIVE for c in result.capabilities)
        
        # Filter by risk level
        result = await capability_service.list_capabilities(risk_level=CapabilityRiskLevel.HIGH)
        assert all(c.risk_level == CapabilityRiskLevel.HIGH for c in result.capabilities)
        
        # Filter by tags
        result = await capability_service.list_capabilities(tags=["important"])
        assert all("important" in (c.tags or []) for c in result.capabilities)
    
    @pytest.mark.asyncio
    async def test_update_health(self, capability_service):
        """Test updating capability health."""
        capability_data = CapabilityCreate(
            name="test.health",
            display_name="Health Test",
            version="1.0.0",
        )
        
        await capability_service.register_capability(capability_data)
        
        health_check = CapabilityHealthCheck(
            capability_id="test.health",
            status=CapabilityHealth.HEALTHY,
            message="All systems operational",
            checked_at=datetime.utcnow(),
        )
        
        updated = await capability_service.update_health("test.health", health_check)
        
        assert updated.health_status == "healthy"
        assert updated.health_checked_at is not None
    
    @pytest.mark.asyncio
    async def test_get_capability_for_execution(self, capability_service):
        """Test getting capability metadata for execution."""
        capability_data = CapabilityCreate(
            name="test.execution",
            display_name="Execution Test",
            version="1.0.0",
            description="For execution",
            required_actions=["read_only", "reversible_local_change"],
            requires_credentials=True,
            credential_types=["api_key"],
        )
        
        await capability_service.register_capability(capability_data)
        
        metadata = await capability_service.get_capability_for_execution("test.execution")
        
        assert metadata["name"] == "test.execution"
        assert metadata["display_name"] == "Execution Test"
        assert "read_only" in metadata["required_actions"]
        assert metadata["requires_credentials"] is True
        assert "api_key" in metadata["credential_types"]
    
    @pytest.mark.asyncio
    async def test_get_capability_for_execution_inactive(self, capability_service):
        """Test getting inactive capability for execution fails."""
        capability_data = CapabilityCreate(
            name="test.inactive_exec",
            display_name="Inactive Exec",
            version="1.0.0",
            status=CapabilityStatus.INACTIVE,
        )
        
        await capability_service.register_capability(capability_data)
        
        with pytest.raises(CapabilityError) as exc_info:
            await capability_service.get_capability_for_execution("test.inactive_exec")
        
        assert exc_info.value.code == "CAPABILITY_NOT_ACTIVE"