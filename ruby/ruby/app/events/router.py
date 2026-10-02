"""Ruby Events - API Router"""

import uuid
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ruby.database.connection import get_db_session
from ruby.app.auth.dependencies import get_current_user, get_current_superuser
from ruby.app.events.models import (
    EventCreate,
    EventResponse,
    EventListResponse,
    EventProcessRequest,
)
from ruby.app.events.service import EventService
from ruby.database.models import User, EventStatus


router = APIRouter(prefix="/events", tags=["events"])


@router.post("", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
async def create_event(
    event_data: EventCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> EventResponse:
    """Create a new event."""
    service = EventService(session)
    event = await service.create_event(event_data)
    return EventResponse.model_validate(event)


@router.get("", response_model=EventListResponse)
async def list_events(
    event_type: Optional[str] = Query(None),
    source: Optional[str] = Query(None),
    user_id: Optional[uuid.UUID] = Query(None),
    task_id: Optional[uuid.UUID] = Query(None),
    status: Optional[str] = Query(None),
    correlation_id: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> EventListResponse:
    """List events (admin can see all, users see their own)."""
    service = EventService(session)
    
    status_enum = None
    if status:
        try:
            status_enum = EventStatus(status)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid status: {status}")
    
    # Non-superusers can only see their own events
    if not current_user.is_superuser:
        user_id = current_user.id
    
    return await service.list_events(
        event_type, source, user_id, task_id, status_enum, correlation_id, page, page_size
    )


@router.get("/{event_id}", response_model=EventResponse)
async def get_event(
    event_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> EventResponse:
    """Get an event by ID."""
    service = EventService(session)
    event = await service.get_event(event_id)
    
    # Check access
    if not current_user.is_superuser and event.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    
    return EventResponse.model_validate(event)


@router.post("/{event_id}/process", response_model=EventResponse)
async def process_event(
    event_id: uuid.UUID,
    current_user: User = Depends(get_current_superuser),
    session: AsyncSession = Depends(get_db_session),
) -> EventResponse:
    """Mark event as processing (admin only)."""
    service = EventService(session)
    event = await service.process_event(event_id)
    return EventResponse.model_validate(event)


@router.post("/{event_id}/complete", response_model=EventResponse)
async def complete_event(
    event_id: uuid.UUID,
    current_user: User = Depends(get_current_superuser),
    session: AsyncSession = Depends(get_db_session),
) -> EventResponse:
    """Mark event as completed (admin only)."""
    service = EventService(session)
    event = await service.complete_event(event_id)
    return EventResponse.model_validate(event)


@router.post("/{event_id}/fail", response_model=EventResponse)
async def fail_event(
    event_id: uuid.UUID,
    error: str = Query(...),
    current_user: User = Depends(get_current_superuser),
    session: AsyncSession = Depends(get_db_session),
) -> EventResponse:
    """Mark event as failed (admin only)."""
    service = EventService(session)
    event = await service.fail_event(event_id, error)
    return EventResponse.model_validate(event)


@router.post("/{event_id}/retry", response_model=EventResponse)
async def retry_event(
    event_id: uuid.UUID,
    current_user: User = Depends(get_current_superuser),
    session: AsyncSession = Depends(get_db_session),
) -> EventResponse:
    """Retry a failed event (admin only)."""
    service = EventService(session)
    event = await service.retry_event(event_id)
    return EventResponse.model_validate(event)


@router.post("/batch-process", response_model=Dict[str, Any])
async def batch_process_events(
    request: EventProcessRequest,
    current_user: User = Depends(get_current_superuser),
    session: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """Process multiple events (admin only)."""
    service = EventService(session)
    return await service.batch_process(request)