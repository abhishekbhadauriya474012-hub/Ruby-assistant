"""Ruby Devices - API Router"""

import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ruby.database.connection import get_db_session
from ruby.app.auth.dependencies import get_current_user
from ruby.app.devices.models import (
    DeviceRegister,
    DeviceUpdate,
    DeviceAuth,
    DeviceResponse,
    DeviceListResponse,
    DeviceAuthResponse,
)
from ruby.app.devices.service import DeviceService
from ruby.database.models import User, DeviceStatus, DeviceType


router = APIRouter(prefix="/devices", tags=["devices"])


@router.post("/register", response_model=DeviceAuthResponse, status_code=status.HTTP_201_CREATED)
async def register_device(
    device_data: DeviceRegister,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> DeviceAuthResponse:
    """Register a new device."""
    service = DeviceService(session)
    return await service.register_device(current_user.id, device_data)


@router.post("/authenticate", response_model=DeviceResponse)
async def authenticate_device(
    auth_data: DeviceAuth,
    session: AsyncSession = Depends(get_db_session),
) -> DeviceResponse:
    """Authenticate a device."""
    service = DeviceService(session)
    device = await service.authenticate_device(auth_data)
    return DeviceResponse.model_validate(device)


@router.post("/heartbeat", response_model=DeviceResponse)
async def device_heartbeat(
    device_id: uuid.UUID,
    status: str = Query("online"),
    capabilities: Optional[List[str]] = Query(None),
    session: AsyncSession = Depends(get_db_session),
) -> DeviceResponse:
    """Update device heartbeat (requires prior authentication)."""
    # In a real implementation, this would use the authenticated device context
    # For Phase 1, we'll allow it with device_id
    from ruby.database.models import DeviceStatus
    
    try:
        status_enum = DeviceStatus(status)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid status: {status}")
    
    service = DeviceService(session)
    device = await service.update_heartbeat(device_id, status_enum, capabilities)
    return DeviceResponse.model_validate(device)


@router.get("", response_model=DeviceListResponse)
async def list_devices(
    status: Optional[str] = Query(None),
    device_type: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> DeviceListResponse:
    """List devices for the current user."""
    service = DeviceService(session)
    
    status_enum = None
    if status:
        try:
            status_enum = DeviceStatus(status)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid status: {status}")
    
    type_enum = None
    if device_type:
        try:
            type_enum = DeviceType(device_type)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid device type: {device_type}")
    
    return await service.list_devices(current_user.id, status_enum, type_enum, page, page_size)


@router.get("/{device_id}", response_model=DeviceResponse)
async def get_device(
    device_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> DeviceResponse:
    """Get a device by ID."""
    service = DeviceService(session)
    device = await service.get_device(device_id, current_user.id)
    return DeviceResponse.model_validate(device)


@router.patch("/{device_id}", response_model=DeviceResponse)
async def update_device(
    device_id: str,
    device_data: DeviceUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> DeviceResponse:
    """Update device information."""
    service = DeviceService(session)
    device = await service.update_device(device_id, current_user.id, device_data)
    return DeviceResponse.model_validate(device)


@router.post("/{device_id}/revoke", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_device(
    device_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Revoke a device."""
    service = DeviceService(session)
    await service.revoke_device(device_id, current_user.id)


@router.delete("/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_device(
    device_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Delete a device."""
    service = DeviceService(session)
    await service.delete_device(device_id, current_user.id)