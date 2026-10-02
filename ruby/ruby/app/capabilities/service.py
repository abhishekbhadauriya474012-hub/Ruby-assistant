"""Ruby Capabilities - Service Layer"""

import uuid
from datetime import datetime, timezone, timezone
from typing import Optional, Dict, Any, List, Tuple
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from ruby.config.settings import get_settings
from ruby.core.exceptions import CapabilityError, CapabilityNotFoundError, ValidationError, ConflictError
from ruby.database.models import Capability, CapabilityStatus, CapabilityRiskLevel
from ruby.app.capabilities.models import (
    CapabilityCreate,
    CapabilityUpdate,
    CapabilityResponse,
    CapabilityListResponse,
    CapabilityHealthCheck,
    CapabilityHealth,
)


class CapabilityService:
    """Service for managing capability registry."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.settings = get_settings()
    
    async def register_capability(self, capability_data: CapabilityCreate) -> Capability:
        """Register a new capability."""
        # Check if capability already exists
        existing = await self.session.execute(
            select(Capability).where(Capability.name == capability_data.name)
        )
        if existing.scalar_one_or_none():
            raise ConflictError(f"Capability already exists: {capability_data.name}")
        
        capability = Capability(
            name=capability_data.name,
            display_name=capability_data.display_name,
            version=capability_data.version,
            description=capability_data.description,
            status=capability_data.status,
            required_actions=capability_data.required_actions,
            required_scopes=capability_data.required_scopes,
            requires_credentials=capability_data.requires_credentials,
            credential_types=capability_data.credential_types,
            risk_level=capability_data.risk_level,
            config_schema=capability_data.config_schema,
            default_config=capability_data.default_config,
            tags=capability_data.tags,
            documentation_url=capability_data.documentation_url,
            health_status="unknown",
        )
        
        self.session.add(capability)
        await self.session.commit()
        await self.session.refresh(capability)
        
        return capability
    
    async def get_capability(self, capability_id: str) -> Capability:
        """Get a capability by name."""
        result = await self.session.execute(
            select(Capability).where(Capability.name == capability_id)
        )
        capability = result.scalar_one_or_none()
        
        if not capability:
            raise CapabilityNotFoundError(capability_id)
        
        return capability
    
    async def get_capability_by_id(self, capability_id: uuid.UUID) -> Capability:
        """Get a capability by UUID."""
        result = await self.session.execute(
            select(Capability).where(Capability.id == capability_id)
        )
        capability = result.scalar_one_or_none()
        
        if not capability:
            raise CapabilityNotFoundError(str(capability_id))
        
        return capability
    
    async def update_capability(
        self,
        capability_id: str,
        capability_data: CapabilityUpdate
    ) -> Capability:
        """Update a capability."""
        capability = await self.get_capability(capability_id)
        
        if capability_data.display_name is not None:
            capability.display_name = capability_data.display_name
        if capability_data.version is not None:
            capability.version = capability_data.version
        if capability_data.description is not None:
            capability.description = capability_data.description
        if capability_data.status is not None:
            capability.status = capability_data.status
        if capability_data.required_actions is not None:
            capability.required_actions = capability_data.required_actions
        if capability_data.required_scopes is not None:
            capability.required_scopes = capability_data.required_scopes
        if capability_data.requires_credentials is not None:
            capability.requires_credentials = capability_data.requires_credentials
        if capability_data.credential_types is not None:
            capability.credential_types = capability_data.credential_types
        if capability_data.risk_level is not None:
            capability.risk_level = capability_data.risk_level
        if capability_data.health_status is not None:
            capability.health_status = capability_data.health_status
            capability.health_checked_at = datetime.now(timezone.utc)
        if capability_data.config_schema is not None:
            capability.config_schema = capability_data.config_schema
        if capability_data.default_config is not None:
            capability.default_config = capability_data.default_config
        if capability_data.tags is not None:
            capability.tags = capability_data.tags
        if capability_data.documentation_url is not None:
            capability.documentation_url = capability_data.documentation_url
        
        capability.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(capability)
        
        return capability
    
    async def list_capabilities(
        self,
        status: Optional[CapabilityStatus] = None,
        risk_level: Optional[CapabilityRiskLevel] = None,
        tags: Optional[List[str]] = None,
        page: int = 1,
        page_size: int = 50
    ) -> CapabilityListResponse:
        """List capabilities with filtering."""
        query = select(Capability)
        
        if status:
            query = query.where(Capability.status == status)
        if risk_level:
            query = query.where(Capability.risk_level == risk_level)
        if tags:
            # Filter by any of the provided tags
            for tag in tags:
                query = query.where(Capability.tags.contains([tag]))
        
        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar()
        
        # Apply pagination
        query = query.order_by(Capability.name)
        query = query.offset((page - 1) * page_size).limit(page_size)
        
        result = await self.session.execute(query)
        capabilities = result.scalars().all()
        
        return CapabilityListResponse(
            capabilities=[CapabilityResponse.model_validate(c) for c in capabilities],
            total=total
        )
    
    async def update_health(
        self,
        capability_id: str,
        health_check: CapabilityHealthCheck
    ) -> Capability:
        """Update capability health status."""
        capability = await self.get_capability(capability_id)
        
        capability.health_status = health_check.status.value
        capability.health_checked_at = health_check.checked_at
        capability.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(capability)
        
        return capability
    
    async def get_capability_for_execution(
        self,
        capability_id: str
    ) -> Dict[str, Any]:
        """Get capability metadata for execution (Hermes integration)."""
        capability = await self.get_capability(capability_id)
        
        if capability.status != CapabilityStatus.ACTIVE:
            raise CapabilityError(
                f"Capability is not active: {capability.status.value}",
                capability_id=capability_id,
                code="CAPABILITY_NOT_ACTIVE"
            )
        
        if capability.health_status in ("unhealthy", "degraded"):
            raise CapabilityError(
                f"Capability health is {capability.health_status}",
                capability_id=capability_id,
                code="CAPABILITY_UNHEALTHY"
            )
        
        return {
            "id": str(capability.id),
            "name": capability.name,
            "display_name": capability.display_name,
            "version": capability.version,
            "description": capability.description,
            "required_actions": capability.required_actions or [],
            "required_scopes": capability.required_scopes or [],
            "requires_credentials": capability.requires_credentials,
            "credential_types": capability.credential_types or [],
            "risk_level": capability.risk_level.value,
            "config_schema": capability.config_schema,
            "default_config": capability.default_config,
        }
    
    async def delete_capability(self, capability_id: str) -> bool:
        """Delete a capability (admin only)."""
        capability = await self.get_capability(capability_id)
        
        await self.session.delete(capability)
        await self.session.commit()
        
        return True