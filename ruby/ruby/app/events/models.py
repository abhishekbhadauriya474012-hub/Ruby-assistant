"""Ruby Events - Models"""

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, ConfigDict


class EventStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    ARCHIVED = "archived"


class EventCreate(BaseModel):
    event_type: str = Field(..., min_length=1, max_length=100)
    source: str = Field(..., min_length=1, max_length=255)
    user_id: Optional[uuid.UUID] = None
    task_id: Optional[uuid.UUID] = None
    correlation_id: Optional[str] = Field(None, max_length=255)
    payload: Optional[Dict[str, Any]] = None
    payload_reference: Optional[str] = Field(None, max_length=500)


class EventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: uuid.UUID
    event_type: str
    source: str
    user_id: Optional[uuid.UUID]
    task_id: Optional[uuid.UUID]
    correlation_id: Optional[str]
    payload: Optional[Dict[str, Any]]
    payload_reference: Optional[str]
    status: EventStatus
    error: Optional[str]
    retry_count: int
    processed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class EventListResponse(BaseModel):
    events: List[EventResponse]
    total: int


class EventProcessRequest(BaseModel):
    event_ids: List[uuid.UUID]