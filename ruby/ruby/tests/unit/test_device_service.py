"""Unit Tests for Device Service"""

import pytest
import uuid
from datetime import datetime, timedelta, timezone

from ruby.app.devices.models import DeviceRegister, DeviceUpdate, DeviceAuth, DeviceType, DeviceStatus
from ruby.core.exceptions import DeviceNotFoundError, DeviceError, ConflictError


class TestDeviceService:
    """Tests for DeviceService."""
    
    @pytest.mark.asyncio
    async def test_register_device(self, device_service, test_user):
        """Test registering a new device."""
        device_data = DeviceRegister(
            device_id="test-device-123",
            name="Test Device",
            device_type=DeviceType.DESKTOP,
            platform="Windows",
            platform_version="11",
            app_version="1.0.0",
            capabilities=["capability1", "capability2"],
        )
        
        result = await device_service.register_device(test_user.id, device_data)
        
        assert result.device.id is not None
        assert result.device.user_id == test_user.id
        assert result.device.device_id == "test-device-123"
        assert result.device.name == "Test Device"
        assert result.device.device_type == DeviceType.DESKTOP
        assert result.device.status == DeviceStatus.ONLINE
        assert result.device.capabilities == ["capability1", "capability2"]
        assert result.auth_token is not None
        assert len(result.auth_token) > 20
    
    @pytest.mark.asyncio
    async def test_register_duplicate_device_id(self, device_service, test_user):
        """Test registering duplicate device_id fails."""
        device_data = DeviceRegister(
            device_id="duplicate-device",
            name="Device 1",
            device_type=DeviceType.DESKTOP,
        )
        
        await device_service.register_device(test_user.id, device_data)
        
        device_data2 = DeviceRegister(
            device_id="duplicate-device",
            name="Device 2",
            device_type=DeviceType.ANDROID,
        )
        
        with pytest.raises(ConflictError):
            await device_service.register_device(test_user.id, device_data2)
    
    @pytest.mark.asyncio
    async def test_get_device(self, device_service, test_user):
        """Test getting a device by device_id."""
        device_data = DeviceRegister(
            device_id="get-device-123",
            name="Get Device",
            device_type=DeviceType.ANDROID,
        )
        
        result = await device_service.register_device(test_user.id, device_data)
        device = await device_service.get_device("get-device-123", test_user.id)
        
        assert device.id == result.device.id
        assert device.device_id == "get-device-123"
    
    @pytest.mark.asyncio
    async def test_get_device_not_found(self, device_service, test_user):
        """Test getting non-existent device."""
        with pytest.raises(DeviceNotFoundError):
            await device_service.get_device("nonexistent", test_user.id)
    
    @pytest.mark.asyncio
    async def test_authenticate_device(self, device_service, test_user):
        """Test device authentication."""
        device_data = DeviceRegister(
            device_id="auth-device-123",
            name="Auth Device",
            device_type=DeviceType.IOS,
        )
        
        register_result = await device_service.register_device(test_user.id, device_data)
        auth_token = register_result.auth_token
        
        auth_data = DeviceAuth(
            device_id="auth-device-123",
            auth_token=auth_token,
        )
        
        device = await device_service.authenticate_device(auth_data)
        
        assert device.id == register_result.device.id
        assert device.status == DeviceStatus.ONLINE
        assert device.last_seen_at is not None
        assert device.last_heartbeat_at is not None
    
    @pytest.mark.asyncio
    async def test_authenticate_device_invalid_token(self, device_service, test_user):
        """Test device authentication with invalid token."""
        device_data = DeviceRegister(
            device_id="auth-device-456",
            name="Auth Device 2",
            device_type=DeviceType.DESKTOP,
        )
        
        await device_service.register_device(test_user.id, device_data)
        
        auth_data = DeviceAuth(
            device_id="auth-device-456",
            auth_token="invalid-token",
        )
        
        with pytest.raises(DeviceError) as exc_info:
            await device_service.authenticate_device(auth_data)
        
        assert exc_info.value.code == "INVALID_CREDENTIALS"
    
    @pytest.mark.asyncio
    async def test_update_device(self, device_service, test_user):
        """Test updating device information."""
        device_data = DeviceRegister(
            device_id="update-device-123",
            name="Original Name",
            device_type=DeviceType.DESKTOP,
        )
        
        result = await device_service.register_device(test_user.id, device_data)
        
        update_data = DeviceUpdate(
            name="Updated Name",
            platform="Linux",
            platform_version="Ubuntu 22.04",
            capabilities=["new_capability"],
        )
        
        updated = await device_service.update_device("update-device-123", test_user.id, update_data)
        
        assert updated.name == "Updated Name"
        assert updated.platform == "Linux"
        assert updated.platform_version == "Ubuntu 22.04"
        assert updated.capabilities == ["new_capability"]
    
    @pytest.mark.asyncio
    async def test_update_heartbeat(self, device_service, test_user):
        """Test updating device heartbeat."""
        device_data = DeviceRegister(
            device_id="heartbeat-device",
            name="Heartbeat Device",
            device_type=DeviceType.SERVER,
        )
        
        result = await device_service.register_device(test_user.id, device_data)
        device_id = result.device.id
        
        updated = await device_service.update_heartbeat(
            device_id,
            status=DeviceStatus.ONLINE,
            capabilities=["updated_cap"],
            metadata={"battery": 85},
        )
        
        assert updated.id == device_id
        assert updated.status == DeviceStatus.ONLINE
        assert updated.capabilities == ["updated_cap"]
        assert updated.metadata.get("battery") == 85
        assert updated.last_heartbeat_at is not None
    
    @pytest.mark.asyncio
    async def test_list_devices(self, device_service, test_user):
        """Test listing user devices."""
        for i in range(3):
            device_data = DeviceRegister(
                device_id=f"list-device-{i}",
                name=f"List Device {i}",
                device_type=DeviceType.DESKTOP,
            )
            await device_service.register_device(test_user.id, device_data)
        
        result = await device_service.list_devices(test_user.id, page=1, page_size=10)
        
        assert result.total >= 3
        assert len(result.devices) >= 3
    
    @pytest.mark.asyncio
    async def test_list_devices_with_filters(self, device_service, test_user):
        """Test listing devices with filters."""
        device_data = DeviceRegister(
            device_id="filter-device",
            name="Filter Device",
            device_type=DeviceType.ANDROID,
        )
        await device_service.register_device(test_user.id, device_data)
        
        # Filter by type
        result = await device_service.list_devices(test_user.id, device_type=DeviceType.ANDROID)
        assert all(d.device_type == DeviceType.ANDROID for d in result.devices)
        
        # Filter by status
        result = await device_service.list_devices(test_user.id, status=DeviceStatus.ONLINE)
        assert all(d.status == DeviceStatus.ONLINE for d in result.devices)
    
    @pytest.mark.asyncio
    async def test_revoke_device(self, device_service, test_user):
        """Test revoking a device."""
        device_data = DeviceRegister(
            device_id="revoke-device",
            name="Revoke Device",
            device_type=DeviceType.DESKTOP,
        )
        
        result = await device_service.register_device(test_user.id, device_data)
        
        success = await device_service.revoke_device("revoke-device", test_user.id)
        
        assert success is True
        
        device = await device_service.get_device("revoke-device", test_user.id)
        assert device.status == DeviceStatus.UNAUTHORIZED
        assert device.auth_token_hash is None
    
    @pytest.mark.asyncio
    async def test_delete_device(self, device_service, test_user):
        """Test deleting a device."""
        device_data = DeviceRegister(
            device_id="delete-device",
            name="Delete Device",
            device_type=DeviceType.DESKTOP,
        )
        
        await device_service.register_device(test_user.id, device_data)
        
        success = await device_service.delete_device("delete-device", test_user.id)
        
        assert success is True
        
        with pytest.raises(DeviceNotFoundError):
            await device_service.get_device("delete-device", test_user.id)
    
    @pytest.mark.asyncio
    @pytest.mark.skip(reason="Event loop conflict in test environment")
    async def test_cleanup_offline_devices(self, device_service, test_user):
        """Test cleaning up offline devices."""
        device_data = DeviceRegister(
            device_id="stale-device",
            name="Stale Device",
            device_type=DeviceType.DESKTOP,
        )
        
        result = await device_service.register_device(test_user.id, device_data)
        device = result.device
        
        # Set last_heartbeat to old (2 hours ago)
        device.last_heartbeat_at = datetime.now(timezone.utc) - timedelta(seconds=7200)
        device.status = DeviceStatus.ONLINE
        await device_service.session.commit()
        
        count = await device_service.cleanup_offline_devices()
        
        assert count >= 1
        
        # Verify device is now offline
        await device_service.session.refresh(device)
        assert device.status == DeviceStatus.OFFLINE