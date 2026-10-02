"""Ruby Events - Service Layer"""

import uuid
from datetime import datetime, timezone, timezone
from typing import Optional, Dict, Any, List, Tuple
from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from ruby.config.settings import get_settings
from ruby.core.exceptions import EventError, ValidationError
from ruby.database.models import Event, EventStatus, User, Task
from ruby.app.events.models import (
    EventCreate,
    EventResponse,
    EventListResponse,
    EventProcessRequest,
)


class EventService:
    """Service for managing events."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.settings = get_settings()
    
    async def create_event(self, event_data: EventCreate) -> Event:
        """Create a new event."""
        # Validate payload size
        if event_data.payload:
            import json
            payload_size = len(json.dumps(event_data.payload).encode())
            if payload_size > self.settings.events.max_event_payload_size_bytes:
                raise ValidationError(
                    f"Event payload too large: {payload_size} bytes (max {self.settings.events.max_event_payload_size_bytes})"
                )
        
        # Validate user exists if provided
        if event_data.user_id:
            user_result = await self.session.execute(
                select(User).where(User.id == event_data.user_id)
            )
            if not user_result.scalar_one_or_none():
                raise ValidationError(f"User not found: {event_data.user_id}")
        
        # Validate task exists if provided
        if event_data.task_id:
            task_result = await self.session.execute(
                select(Task).where(Task.id == event_data.task_id)
            )
            if not task_result.scalar_one_or_none():
                raise ValidationError(f"Task not found: {event_data.task_id}")
        
        event = Event(
            event_type=event_data.event_type,
            source=event_data.source,
            user_id=event_data.user_id,
            task_id=event_data.task_id,
            correlation_id=event_data.correlation_id,
            payload=event_data.payload,
            payload_reference=event_data.payload_reference,
            status=EventStatus.PENDING,
        )
        
        self.session.add(event)
        await self.session.commit()
        await self.session.refresh(event)
        
        return event
    
    async def get_event(self, event_id: uuid.UUID) -> Event:
        """Get an event by ID."""
        result = await self.session.execute(
            select(Event).where(Event.id == event_id)
        )
        event = result.scalar_one_or_none()
        
        if not event:
            raise EventError(f"Event not found: {event_id}")
        
        return event
    
    async def list_events(
        self,
        event_type: Optional[str] = None,
        source: Optional[str] = None,
        user_id: Optional[uuid.UUID] = None,
        task_id: Optional[uuid.UUID] = None,
        status: Optional[EventStatus] = None,
        correlation_id: Optional[str] = None,
        page: int = 1,
        page_size: int = 50
    ) -> EventListResponse:
        """List events with filtering."""
        query = select(Event)
        
        if event_type:
            query = query.where(Event.event_type == event_type)
        if source:
            query = query.where(Event.source == source)
        if user_id:
            query = query.where(Event.user_id == user_id)
        if task_id:
            query = query.where(Event.task_id == task_id)
        if status:
            query = query.where(Event.status == status)
        if correlation_id:
            query = query.where(Event.correlation_id == correlation_id)
        
        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar()
        
        # Apply pagination
        query = query.order_by(Event.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        
        result = await self.session.execute(query)
        events = result.scalars().all()
        
        return EventListResponse(
            events=[EventResponse.model_validate(e) for e in events],
            total=total
        )
    
    async def process_event(self, event_id: uuid.UUID) -> Event:
        """Mark an event as processing."""
        event = await self.get_event(event_id)
        
        if event.status != EventStatus.PENDING:
            raise EventError(f"Event cannot be processed in status: {event.status.value}")
        
        event.status = EventStatus.PROCESSING
        event.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(event)
        
        return event
    
    async def complete_event(self, event_id: uuid.UUID) -> Event:
        """Mark an event as completed."""
        event = await self.get_event(event_id)
        
        event.status = EventStatus.COMPLETED
        event.processed_at = datetime.now(timezone.utc)
        event.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(event)
        
        return event
    
    async def fail_event(self, event_id: uuid.UUID, error: str) -> Event:
        """Mark an event as failed."""
        event = await self.get_event(event_id)
        
        event.status = EventStatus.FAILED
        event.error = error
        event.retry_count += 1
        event.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(event)
        
        return event
    
    async def retry_event(self, event_id: uuid.UUID) -> Event:
        """Retry a failed event."""
        event = await self.get_event(event_id)
        
        if event.status != EventStatus.FAILED:
            raise EventError(f"Event cannot be retried in status: {event.status.value}")
        
        event.status = EventStatus.PENDING
        event.error = None
        event.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(event)
        
        return event
    
    async def batch_process(self, request: EventProcessRequest) -> Dict[str, Any]:
        """Process multiple events."""
        results = {"processed": 0, "failed": 0, "errors": []}
        
        for event_id in request.event_ids:
            try:
                await self.process_event(event_id)
                # In real implementation, this would call the actual event handler
                await self.complete_event(event_id)
                results["processed"] += 1
            except Exception as e:
                await self.fail_event(event_id, str(e))
                results["failed"] += 1
                results["errors"].append({"event_id": str(event_id), "error": str(e)})
        
        return results
    
    async def cleanup_old_events(self) -> int:
        """Clean up old events based on retention policy."""
        from datetime import timedelta
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.settings.events.event_retention_days)
        
        result = await self.session.execute(
            select(Event).where(
                Event.status.in_([EventStatus.COMPLETED, EventStatus.FAILED, EventStatus.ARCHIVED]),
                Event.created_at < cutoff
            )
        )
        old_events = result.scalars().all()
        
        count = 0
        for event in old_events:
            await self.session.delete(event)
            count += 1
        
        await self.session.commit()
        
        return count