"""Ruby Notifications - Service Layer"""

import uuid
from datetime import datetime, timezone, timezone
from typing import Optional, Dict, Any, List, Tuple
from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from ruby.config.settings import get_settings
from ruby.core.exceptions import NotificationError, ValidationError
from ruby.database.models import Notification, NotificationPriority, NotificationChannel, NotificationStatus, User, Task, Event
from ruby.app.notifications.models import (
    NotificationCreate,
    NotificationUpdate,
    NotificationResponse,
    NotificationListResponse,
)


class NotificationService:
    """Service for managing notifications."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.settings = get_settings()
    
    async def create_notification(self, notification_data: NotificationCreate) -> Notification:
        """Create a new notification."""
        # Validate user exists
        user_result = await self.session.execute(
            select(User).where(User.id == notification_data.user_id)
        )
        if not user_result.scalar_one_or_none():
            raise ValidationError(f"User not found: {notification_data.user_id}")
        
        # Check notification limit
        count_result = await self.session.execute(
            select(func.count()).where(
                Notification.user_id == notification_data.user_id,
                Notification.status.in_([NotificationStatus.PENDING, NotificationStatus.SENT, NotificationStatus.DELIVERED])
            )
        )
        count = count_result.scalar()
        if count >= self.settings.notifications.max_notifications_per_user:
            raise NotificationError(
                f"Notification limit reached for user: {self.settings.notifications.max_notifications_per_user}"
            )
        
        # Validate task if provided
        if notification_data.task_id:
            task_result = await self.session.execute(
                select(Task).where(Task.id == notification_data.task_id)
            )
            if not task_result.scalar_one_or_none():
                raise ValidationError(f"Task not found: {notification_data.task_id}")
        
        # Validate event if provided
        if notification_data.event_id:
            event_result = await self.session.execute(
                select(Event).where(Event.id == notification_data.event_id)
            )
            if not event_result.scalar_one_or_none():
                raise ValidationError(f"Event not found: {notification_data.event_id}")
        
        notification = Notification(
            user_id=notification_data.user_id,
            task_id=notification_data.task_id,
            event_id=notification_data.event_id,
            type=notification_data.type,
            priority=notification_data.priority,
            title=notification_data.title,
            body=notification_data.body,
            channel=notification_data.channel,
            data=notification_data.data,
            status=NotificationStatus.PENDING,
        )
        
        self.session.add(notification)
        await self.session.commit()
        await self.session.refresh(notification)
        
        return notification
    
    async def get_notification(
        self,
        notification_id: uuid.UUID,
        user_id: uuid.UUID
    ) -> Notification:
        """Get a notification by ID for a user."""
        result = await self.session.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.user_id == user_id
            )
        )
        notification = result.scalar_one_or_none()
        
        if not notification:
            raise NotificationError(f"Notification not found: {notification_id}")
        
        return notification
    
    async def list_notifications(
        self,
        user_id: uuid.UUID,
        status: Optional[NotificationStatus] = None,
        channel: Optional[NotificationChannel] = None,
        page: int = 1,
        page_size: int = 50
    ) -> NotificationListResponse:
        """List notifications for a user."""
        query = select(Notification).where(Notification.user_id == user_id)
        
        if status:
            query = query.where(Notification.status == status)
        if channel:
            query = query.where(Notification.channel == channel)
        
        # Count total and unread
        total_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(total_query)
        total = total_result.scalar()
        
        unread_query = select(func.count()).where(
            Notification.user_id == user_id,
            Notification.status.in_([NotificationStatus.PENDING, NotificationStatus.SENT, NotificationStatus.DELIVERED])
        )
        unread_result = await self.session.execute(unread_query)
        unread_count = unread_result.scalar()
        
        # Apply pagination
        query = query.order_by(Notification.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        
        result = await self.session.execute(query)
        notifications = result.scalars().all()
        
        return NotificationListResponse(
            notifications=[NotificationResponse.model_validate(n) for n in notifications],
            total=total,
            unread_count=unread_count
        )
    
    async def update_notification(
        self,
        notification_id: uuid.UUID,
        user_id: uuid.UUID,
        notification_data: NotificationUpdate
    ) -> Notification:
        """Update a notification."""
        notification = await self.get_notification(notification_id, user_id)
        
        if notification_data.status is not None:
            notification.status = notification_data.status
            if notification_data.status == NotificationStatus.SENT and not notification.sent_at:
                notification.sent_at = datetime.now(timezone.utc)
            elif notification_data.status == NotificationStatus.DELIVERED and not notification.delivered_at:
                notification.delivered_at = datetime.now(timezone.utc)
            elif notification_data.status == NotificationStatus.READ and not notification.read_at:
                notification.read_at = datetime.now(timezone.utc)
            elif notification_data.status == NotificationStatus.DISMISSED and not notification.dismissed_at:
                notification.dismissed_at = datetime.now(timezone.utc)
        
        if notification_data.read_at is not None:
            notification.read_at = notification_data.read_at
        if notification_data.dismissed_at is not None:
            notification.dismissed_at = notification_data.dismissed_at
        if notification_data.error is not None:
            notification.error = notification_data.error
        
        notification.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(notification)
        
        return notification
    
    async def mark_as_read(self, notification_id: uuid.UUID, user_id: uuid.UUID) -> Notification:
        """Mark a notification as read."""
        return await self.update_notification(
            notification_id,
            user_id,
            NotificationUpdate(status=NotificationStatus.READ, read_at=datetime.now(timezone.utc))
        )
    
    async def mark_as_dismissed(self, notification_id: uuid.UUID, user_id: uuid.UUID) -> Notification:
        """Mark a notification as dismissed."""
        return await self.update_notification(
            notification_id,
            user_id,
            NotificationUpdate(status=NotificationStatus.DISMISSED, dismissed_at=datetime.now(timezone.utc))
        )
    
    async def mark_all_as_read(self, user_id: uuid.UUID) -> int:
        """Mark all unread notifications as read."""
        result = await self.session.execute(
            select(Notification).where(
                Notification.user_id == user_id,
                Notification.status.in_([NotificationStatus.PENDING, NotificationStatus.SENT, NotificationStatus.DELIVERED])
            )
        )
        notifications = result.scalars().all()
        
        count = 0
        for notification in notifications:
            notification.status = NotificationStatus.READ
            notification.read_at = datetime.now(timezone.utc)
            notification.updated_at = datetime.now(timezone.utc)
            count += 1
        
        await self.session.commit()
        
        return count
    
    async def send_notification(self, notification_id: uuid.UUID) -> Notification:
        """Mark notification as sent (for delivery workers)."""
        result = await self.session.execute(
            select(Notification).where(Notification.id == notification_id)
        )
        notification = result.scalar_one_or_none()
        
        if not notification:
            raise NotificationError(f"Notification not found: {notification_id}")
        
        notification.status = NotificationStatus.SENT
        notification.sent_at = datetime.now(timezone.utc)
        notification.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(notification)
        
        return notification
    
    async def deliver_notification(self, notification_id: uuid.UUID) -> Notification:
        """Mark notification as delivered."""
        result = await self.session.execute(
            select(Notification).where(Notification.id == notification_id)
        )
        notification = result.scalar_one_or_none()
        
        if not notification:
            raise NotificationError(f"Notification not found: {notification_id}")
        
        notification.status = NotificationStatus.DELIVERED
        notification.delivered_at = datetime.now(timezone.utc)
        notification.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(notification)
        
        return notification
    
    async def fail_notification(self, notification_id: uuid.UUID, error: str) -> Notification:
        """Mark notification as failed."""
        result = await self.session.execute(
            select(Notification).where(Notification.id == notification_id)
        )
        notification = result.scalar_one_or_none()
        
        if not notification:
            raise NotificationError(f"Notification not found: {notification_id}")
        
        notification.status = NotificationStatus.FAILED
        notification.error = error
        notification.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(notification)
        
        return notification