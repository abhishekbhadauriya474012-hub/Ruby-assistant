"""Ruby Capabilities - API Router"""

import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ruby.database.connection import get_db_session
from ruby.app.auth.dependencies import get_current_user, get_current_superuser
from ruby.app.capabilities.models import (
    CapabilityCreate,
    CapabilityUpdate,
    CapabilityResponse,
    CapabilityListResponse,
    CapabilityHealthCheck,
)
from ruby.app.capabilities.service import CapabilityService
from ruby.database.models import User, CapabilityStatus, CapabilityRiskLevel


router = APIRouter(prefix="/capabilities", tags=["capabilities"])


@router.post("", response_model=CapabilityResponse, status_code=status.HTTP_201_CREATED)
async def register_capability(
    capability_data: CapabilityCreate,
    current_user: User = Depends(get_current_superuser),
    session: AsyncSession = Depends(get_db_session),
) -> CapabilityResponse:
    """Register a new capability (superuser only)."""
    service = CapabilityService(session)
    capability = await service.register_capability(capability_data)
    return CapabilityResponse.model_validate(capability)


@router.get("", response_model=CapabilityListResponse)
async def list_capabilities(
    status: Optional[str] = Query(None),
    risk_level: Optional[str] = Query(None),
    tags: Optional[List[str]] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> CapabilityListResponse:
    """List all capabilities."""
    service = CapabilityService(session)
    
    status_enum = None
    if status:
        try:
            status_enum = CapabilityStatus(status)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid status: {status}")
    
    risk_enum = None
    if risk_level:
        try:
            risk_enum = CapabilityRiskLevel(risk_level)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid risk level: {risk_level}")
    
    return await service.list_capabilities(status_enum, risk_enum, tags, page, page_size)


@router.get("/{capability_id}", response_model=CapabilityResponse)
async def get_capability(
    capability_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> CapabilityResponse:
    """Get a capability by ID."""
    service = CapabilityService(session)
    capability = await service.get_capability(capability_id)
    return CapabilityResponse.model_validate(capability)


@router.patch("/{capability_id}", response_model=CapabilityResponse)
async def update_capability(
    capability_id: str,
    capability_data: CapabilityUpdate,
    current_user: User = Depends(get_current_superuser),
    session: AsyncSession = Depends(get_db_session),
) -> CapabilityResponse:
    """Update a capability (superuser only)."""
    service = CapabilityService(session)
    capability = await service.update_capability(capability_id, capability_data)
    return CapabilityResponse.model_validate(capability)


@router.post("/{capability_id}/health", response_model=CapabilityResponse)
async def update_capability_health(
    capability_id: str,
    health_check: CapabilityHealthCheck,
    current_user: User = Depends(get_current_superuser),
    session: AsyncSession = Depends(get_db_session),
) -> CapabilityResponse:
    """Update capability health status (superuser only)."""
    service = CapabilityService(session)
    capability = await service.update_health(capability_id, health_check)
    return CapabilityResponse.model_validate(capability)


@router.delete("/{capability_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_capability(
    capability_id: str,
    current_user: User = Depends(get_current_superuser),
    session: AsyncSession = Depends(get_db_session),
):
    """Delete a capability (superuser only)."""
    service = CapabilityService(session)
    await service.delete_capability(capability_id)