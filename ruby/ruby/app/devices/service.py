"""Ruby Devices - Service Layer"""

import uuid
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, List, Tuple
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from ruby.config.settings import get_settings
from ruby.core.exceptions import DeviceError, DeviceNotFoundError, ValidationError, ConflictError
from ruby.database.models import Device, DeviceType, DeviceStatus, User
from ruby.app.devices.models import (
    DeviceRegister,
    DeviceUpdate,
    DeviceHeartbeat,
    DeviceAuth,
    DeviceResponse,
    DeviceListResponse,
    DeviceAuthResponse,
)


class DeviceService:
    """Service for managing device registry."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.settings = get_settings()
    
    def _hash_token(self, token: str) -> str:
        """Hash an auth token for storage."""
        return hashlib.sha256(token.encode()).hexdigest()
    
    def _generate_token(self) -> str:
        """Generate a secure auth token."""
        return secrets.token_urlsafe(32)
    
    async def register_device(
        self,
        user_id: uuid.UUID,
        device_data: DeviceRegister
    ) -> DeviceAuthResponse:
        """Register a new device."""
        # Check if device_id already exists for this user
        existing = await self.session.execute(
            select(Device).where(
                Device.user_id == user_id,
                Device.device_id == device_data.device_id
            )
        )
        if existing.scalar_one_or_none():
            raise ConflictError(f"Device already registered: {device_data.device_id}")
        
        # Generate auth token
        auth_token = self._generate_token()
        auth_token_hash = self._hash_token(auth_token)
        
        device = Device(
            user_id=user_id,
            device_id=device_data.device_id,
            name=device_data.name,
            device_type=device_data.device_type,
            platform=device_data.platform,
            platform_version=device_data.platform_version,
            app_version=device_data.app_version,
            status=DeviceStatus.ONLINE,
            capabilities=device_data.capabilities or [],
            auth_token_hash=auth_token_hash,
            last_seen_at=datetime.now(timezone.utc),
            last_heartbeat_at=datetime.now(timezone.utc),
            metadata=device_data.metadata or {},
        )
        
        self.session.add(device)
        await self.session.commit()
        await self.session.refresh(device)
        
        return DeviceAuthResponse(
            device=DeviceResponse.model_validate(device),
            auth_token=auth_token
        )
    
    async def get_device(self, device_id: str, user_id: uuid.UUID) -> Device:
        """Get a device by device_id for a user."""
        result = await self.session.execute(
            select(Device).where(
                Device.device_id == device_id,
                Device.user_id == user_id
            )
        )
        device = result.scalar_one_or_none()
        
        if not device:
            raise DeviceNotFoundError(device_id)
        
        return device
    
    async def get_device_by_id(self, device_id: uuid.UUID) -> Device:
        """Get a device by UUID."""
        result = await self.session.execute(
            select(Device).where(Device.id == device_id)
        )
        device = result.scalar_one_or_none()
        
        if not device:
            raise DeviceNotFoundError(str(device_id))
        
        return device
    
    async def authenticate_device(self, auth_data: DeviceAuth) -> Device:
        """Authenticate a device using device_id and auth_token."""
        auth_token_hash = self._hash_token(auth_data.auth_token)
        
        result = await self.session.execute(
            select(Device).where(
                Device.device_id == auth_data.device_id,
                Device.auth_token_hash == auth_token_hash
            )
        )
        device = result.scalar_one_or_none()
        
        if not device:
            raise DeviceError("Invalid device credentials", code="INVALID_CREDENTIALS")
        
        if device.status == DeviceStatus.UNAUTHORIZED:
            raise DeviceError("Device is unauthorized", code="UNAUTHORIZED")
        
        # Update last seen
        device.last_seen_at = datetime.now(timezone.utc)
        device.last_heartbeat_at = datetime.now(timezone.utc)
        device.status = DeviceStatus.ONLINE
        
        await self.session.commit()
        await self.session.refresh(device)
        
        return device
    
    async def update_device(
        self,
        device_id: str,
        user_id: uuid.UUID,
        device_data: DeviceUpdate
    ) -> Device:
        """Update device information."""
        device = await self.get_device(device_id, user_id)
        
        if device_data.name is not None:
            device.name = device_data.name
        if device_data.platform is not None:
            device.platform = device_data.platform
        if device_data.platform_version is not None:
            device.platform_version = device_data.platform_version
        if device_data.app_version is not None:
            device.app_version = device_data.app_version
        if device_data.capabilities is not None:
            device.capabilities = device_data.capabilities
        if device_data.metadata is not None:
            device.metadata = device_data.metadata
        if device_data.status is not None:
            device.status = device_data.status
        
        device.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(device)
        
        return device
    
    async def heartbeat(self, heartbeat_data: DeviceHeartbeat) -> Device:
        """Process device heartbeat."""
        auth_token_hash = self._hash_token(heartbeat_data.device_id)  # This is wrong, need auth token
        # Actually we need to get device by device_id and verify token separately
        # For heartbeat, we'll use a different approach - device authenticates first
        raise NotImplementedError("Use authenticate_device first, then call update_heartbeat")
    
    async def update_heartbeat(
        self,
        device_id: uuid.UUID,
        status: DeviceStatus = DeviceStatus.ONLINE,
        capabilities: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Device:
        """Update device heartbeat (after authentication)."""
        device = await self.get_device_by_id(device_id)
        
        device.last_heartbeat_at = datetime.now(timezone.utc)
        device.last_seen_at = datetime.now(timezone.utc)
        device.status = status
        
        if capabilities is not None:
            device.capabilities = capabilities
        if metadata is not None:
            device.metadata = {**(device.metadata or {}), **metadata}
        
        device.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(device)
        
        return device
    
    async def list_devices(
        self,
        user_id: uuid.UUID,
        status: Optional[DeviceStatus] = None,
        device_type: Optional[DeviceType] = None,
        page: int = 1,
        page_size: int = 50
    ) -> DeviceListResponse:
        """List devices for a user."""
        query = select(Device).where(Device.user_id == user_id)
        
        if status:
            query = query.where(Device.status == status)
        if device_type:
            query = query.where(Device.device_type == device_type)
        
        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar()
        
        # Apply pagination
        query = query.order_by(Device.last_seen_at.desc().nullslast())
        query = query.offset((page - 1) * page_size).limit(page_size)
        
        result = await self.session.execute(query)
        devices = result.scalars().all()
        
        return DeviceListResponse(
            devices=[DeviceResponse.model_validate(d) for d in devices],
            total=total
        )
    
    async def revoke_device(self, device_id: str, user_id: uuid.UUID) -> bool:
        """Revoke a device (mark as unauthorized)."""
        device = await self.get_device(device_id, user_id)
        
        device.status = DeviceStatus.UNAUTHORIZED
        device.auth_token_hash = None
        device.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        
        return True
    
    async def delete_device(self, device_id: str, user_id: uuid.UUID) -> bool:
        """Delete a device."""
        device = await self.get_device(device_id, user_id)
        
        await self.session.delete(device)
        await self.session.commit()
        
        return True
    
    async def cleanup_offline_devices(self) -> int:
        """Clean up devices that have been offline too long."""
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=self.settings.devices.cleanup_offline_after_seconds)
        
        result = await self.session.execute(
            select(Device).where(
                Device.status == DeviceStatus.ONLINE,
                Device.last_heartbeat_at < cutoff
            )
        )
        stale_devices = result.scalars().all()
        
        count = 0
        for device in stale_devices:
            device.status = DeviceStatus.OFFLINE
            device.updated_at = datetime.now(timezone.utc)
            count += 1
        
        await self.session.commit()
        
        return count