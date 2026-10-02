"""Ruby Notifications - API Router"""

import uuid
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ruby.database.connection import get_db_session
from ruby.app.auth.dependencies import get_current_user
from ruby.app.notifications.models import (
    NotificationCreate,
    NotificationUpdate,
    NotificationResponse,
    NotificationListResponse,
)
from ruby.app.notifications.service import NotificationService
from ruby.database.models import User, NotificationStatus, NotificationChannel


router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.post("", response_model=NotificationResponse, status_code=status.HTTP_201_CREATED)
async def create_notification(
    notification_data: NotificationCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> NotificationResponse:
    """Create a new notification (for system/internal use)."""
    # In practice, this would be called by internal services
    # Users can only create notifications for themselves
    if notification_data.user_id != current_user.id and not current_user.is_superuser:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot create notifications for other users")
    
    service = NotificationService(session)
    notification = await service.create_notification(notification_data)
    return NotificationResponse.model_validate(notification)


@router.get("", response_model=NotificationListResponse)
async def list_notifications(
    status: Optional[str] = Query(None),
    channel: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> NotificationListResponse:
    """List notifications for the current user."""
    service = NotificationService(session)
    
    status_enum = None
    if status:
        try:
            status_enum = NotificationStatus(status)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid status: {status}")
    
    channel_enum = None
    if channel:
        try:
            channel_enum = NotificationChannel(channel)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid channel: {channel}")
    
    return await service.list_notifications(current_user.id, status_enum, channel_enum, page, page_size)


@router.get("/{notification_id}", response_model=NotificationResponse)
async def get_notification(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> NotificationResponse:
    """Get a notification by ID."""
    service = NotificationService(session)
    notification = await service.get_notification(notification_id, current_user.id)
    return NotificationResponse.model_validate(notification)


@router.patch("/{notification_id}", response_model=NotificationResponse)
async def update_notification(
    notification_id: uuid.UUID,
    notification_data: NotificationUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> NotificationResponse:
    """Update a notification."""
    service = NotificationService(session)
    notification = await service.update_notification(notification_id, current_user.id, notification_data)
    return NotificationResponse.model_validate(notification)


@router.post("/{notification_id}/read", response_model=NotificationResponse)
async def mark_as_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> NotificationResponse:
    """Mark a notification as read."""
    service = NotificationService(session)
    notification = await service.mark_as_read(notification_id, current_user.id)
    return NotificationResponse.model_validate(notification)


@router.post("/{notification_id}/dismiss", response_model=NotificationResponse)
async def mark_as_dismissed(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> NotificationResponse:
    """Mark a notification as dismissed."""
    service = NotificationService(session)
    notification = await service.mark_as_dismissed(notification_id, current_user.id)
    return NotificationResponse.model_validate(notification)


@router.post("/read-all", response_model=Dict[str, int])
async def mark_all_as_read(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> Dict[str, int]:
    """Mark all notifications as read."""
    service = NotificationService(session)
    count = await service.mark_all_as_read(current_user.id)
    return {"marked_as_read": count}