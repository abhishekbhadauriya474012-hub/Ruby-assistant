"""Ruby Notifications - Models"""

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, ConfigDict


class NotificationPriority(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class NotificationChannel(str, Enum):
    IN_APP = "in_app"
    DESKTOP = "desktop"
    ANDROID = "android"
    EMAIL = "email"
    WEBHOOK = "webhook"


class NotificationStatus(str, Enum):
    PENDING = "pending"
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"
    DISMISSED = "dismissed"


class NotificationCreate(BaseModel):
    user_id: uuid.UUID
    task_id: Optional[uuid.UUID] = None
    event_id: Optional[uuid.UUID] = None
    type: str = Field(..., min_length=1, max_length=100)
    priority: NotificationPriority = NotificationPriority.NORMAL
    title: str = Field(..., min_length=1, max_length=500)
    body: Optional[str] = None
    channel: NotificationChannel = NotificationChannel.IN_APP
    data: Optional[Dict[str, Any]] = None


class NotificationUpdate(BaseModel):
    status: Optional[NotificationStatus] = None
    read_at: Optional[datetime] = None
    dismissed_at: Optional[datetime] = None
    error: Optional[str] = None


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: uuid.UUID
    user_id: uuid.UUID
    task_id: Optional[uuid.UUID]
    event_id: Optional[uuid.UUID]
    type: str
    priority: NotificationPriority
    title: str
    body: Optional[str]
    channel: NotificationChannel
    status: NotificationStatus
    data: Optional[Dict[str, Any]]
    sent_at: Optional[datetime]
    delivered_at: Optional[datetime]
    read_at: Optional[datetime]
    dismissed_at: Optional[datetime]
    error: Optional[str]
    created_at: datetime
    updated_at: datetime


class NotificationListResponse(BaseModel):
    notifications: List[NotificationResponse]
    total: int
    unread_count: int