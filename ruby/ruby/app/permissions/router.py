"""Ruby Permissions - API Router"""

import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ruby.database.connection import get_db_session
from ruby.app.auth.dependencies import get_current_user
from ruby.app.permissions.models import (
    PermissionCheckRequest,
    PermissionCheckResponse,
    PermissionGrantRequest,
    PermissionResponse,
    PermissionListResponse,
)
from ruby.app.permissions.service import PermissionService
from ruby.database.models import User


router = APIRouter(prefix="/permissions", tags=["permissions"])


@router.post("/check", response_model=PermissionCheckResponse)
async def check_permission(
    request: PermissionCheckRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> PermissionCheckResponse:
    """Check if the current user has a specific permission."""
    service = PermissionService(session)
    return await service.check_permission(current_user.id, request)


@router.post("/grant", response_model=PermissionResponse, status_code=status.HTTP_201_CREATED)
async def grant_permission(
    request: PermissionGrantRequest,
    target_user_id: uuid.UUID = Query(..., alias="user-id"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> PermissionResponse:
    """Grant a permission to a user (admin/superuser only)."""
    # Check if current user is superuser
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Superuser access required to grant permissions"
        )
    
    service = PermissionService(session)
    return await service.grant_permission(target_user_id, request, current_user.id)


@router.delete("/revoke", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_permission(
    capability_id: str = Query(...),
    action: str = Query(...),
    scope: str = Query("user"),
    scope_id: Optional[str] = Query(None),
    target_user_id: uuid.UUID = Query(..., alias="user-id"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Revoke a permission from a user (admin/superuser only)."""
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Superuser access required to revoke permissions"
        )
    
    from ruby.database.models import PermissionAction, PermissionScope
    
    try:
        action_enum = PermissionAction(action)
        scope_enum = PermissionScope(scope)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid action or scope")
    
    service = PermissionService(session)
    success = await service.revoke_permission(target_user_id, capability_id, action_enum, scope_enum, scope_id)
    
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Permission not found")


@router.get("", response_model=PermissionListResponse)
async def list_permissions(
    capability_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> PermissionListResponse:
    """List permissions for the current user."""
    service = PermissionService(session)
    return await service.list_permissions(current_user.id, capability_id)


@router.get("/{permission_id}", response_model=PermissionResponse)
async def get_permission(
    permission_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> PermissionResponse:
    """Get a specific permission by ID."""
    from ruby.database.models import Permission
    
    result = await session.execute(
        select(Permission).where(Permission.id == permission_id, Permission.user_id == current_user.id)
    )
    permission = result.scalar_one_or_none()
    
    if not permission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Permission not found")
    
    return PermissionResponse.model_validate(permission)