"""Ruby Permissions - Service Layer"""

import uuid
from datetime import datetime, timezone, timezone
from typing import Optional, Dict, Any, List, Tuple
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from ruby.config.settings import get_settings
from ruby.core.exceptions import PermissionError, ValidationError, NotFoundError
from ruby.database.models import Permission, PermissionAction, PermissionScope, PermissionDecision, Capability
from ruby.app.permissions.models import (
    PermissionCheckRequest,
    PermissionCheckResponse,
    PermissionGrantRequest,
    PermissionResponse,
    PermissionListResponse,
    PermissionAction as ModelPermissionAction,
    PermissionScope as ModelPermissionScope,
    PermissionDecision as ModelPermissionDecision,
)


class PermissionService:
    """Centralized permission engine."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.settings = get_settings()
    
    async def check_permission(
        self,
        user_id: uuid.UUID,
        request: PermissionCheckRequest
    ) -> PermissionCheckResponse:
        """
        Check if a user has permission for a capability action.
        
        This is the central permission enforcement point.
        """
        # First, check if capability exists and is active
        capability = await self._get_capability(request.capability_id)
        if not capability:
            raise PermissionError(
                f"Capability not found: {request.capability_id}",
                capability_id=request.capability_id,
                action=request.action.value,
                decision="denied"
            )
        
        if capability.status.value != "active":
            raise PermissionError(
                f"Capability is not active: {capability.status.value}",
                capability_id=request.capability_id,
                action=request.action.value,
                decision="denied"
            )
        
        # Check explicit permission grant
        explicit_permission = await self._get_explicit_permission(
            user_id, request.capability_id, request.action, request.scope, request.scope_id
        )
        
        if explicit_permission:
            if explicit_permission.expires_at and explicit_permission.expires_at < datetime.now(timezone.utc):
                # Expired permission
                pass
            else:
                return self._build_response(explicit_permission, request)
        
        # Check default policy
        default_decision = self._get_default_decision(request.action)
        
        if default_decision == PermissionDecision.ALLOWED:
            return PermissionCheckResponse(
                decision=PermissionDecision.ALLOWED,
                reason="Allowed by default policy",
                capability_id=request.capability_id,
                action=request.action,
                scope=request.scope,
                scope_id=request.scope_id,
                requires_confirmation=False,
            )
        elif default_decision == PermissionDecision.REQUIRES_CONFIRMATION:
            return PermissionCheckResponse(
                decision=PermissionDecision.REQUIRES_CONFIRMATION,
                reason="Requires user confirmation per default policy",
                capability_id=request.capability_id,
                action=request.action,
                scope=request.scope,
                scope_id=request.scope_id,
                requires_confirmation=True,
                confirmation_message=f"Confirm {request.action.value} action on {request.capability_id}",
            )
        else:
            # Default deny
            return PermissionCheckResponse(
                decision=PermissionDecision.DENIED,
                reason="Denied by default policy",
                capability_id=request.capability_id,
                action=request.action,
                scope=request.scope,
                scope_id=request.scope_id,
                requires_confirmation=False,
            )
    
    async def grant_permission(
        self,
        user_id: uuid.UUID,
        request: PermissionGrantRequest,
        granted_by: Optional[uuid.UUID] = None
    ) -> PermissionResponse:
        """Grant or update a permission for a user."""
        # Validate capability exists
        capability = await self._get_capability(request.capability_id)
        if not capability:
            raise NotFoundError(f"Capability not found: {request.capability_id}", "capability", request.capability_id)
        
        # Check if permission already exists
        existing = await self.session.execute(
            select(Permission).where(
                Permission.user_id == user_id,
                Permission.capability_id == request.capability_id,
                Permission.action == request.action,
                Permission.scope == request.scope,
                Permission.scope_id == request.scope_id,
            )
        )
        permission = existing.scalar_one_or_none()
        
        if permission:
            # Update existing
            permission.decision = request.decision
            permission.reason = request.reason
            permission.granted_by = granted_by
            permission.expires_at = request.expires_at
            permission.updated_at = datetime.now(timezone.utc)
        else:
            # Create new
            permission = Permission(
                user_id=user_id,
                capability_id=request.capability_id,
                action=request.action,
                scope=request.scope,
                scope_id=request.scope_id,
                decision=request.decision,
                reason=request.reason,
                granted_by=granted_by,
                expires_at=request.expires_at,
            )
            self.session.add(permission)
        
        await self.session.commit()
        await self.session.refresh(permission)
        
        return PermissionResponse.model_validate(permission)
    
    async def revoke_permission(
        self,
        user_id: uuid.UUID,
        capability_id: str,
        action: PermissionAction,
        scope: PermissionScope = PermissionScope.USER,
        scope_id: Optional[str] = None
    ) -> bool:
        """Revoke a permission."""
        result = await self.session.execute(
            select(Permission).where(
                Permission.user_id == user_id,
                Permission.capability_id == capability_id,
                Permission.action == action,
                Permission.scope == scope,
                Permission.scope_id == scope_id,
            )
        )
        permission = result.scalar_one_or_none()
        
        if not permission:
            return False
        
        await self.session.delete(permission)
        await self.session.commit()
        return True
    
    async def list_permissions(
        self,
        user_id: uuid.UUID,
        capability_id: Optional[str] = None,
    ) -> PermissionListResponse:
        """List all permissions for a user."""
        query = select(Permission).where(Permission.user_id == user_id)
        
        if capability_id:
            query = query.where(Permission.capability_id == capability_id)
        
        # Filter out expired
        query = query.where(
            or_(
                Permission.expires_at.is_(None),
                Permission.expires_at > datetime.now(timezone.utc)
            )
        )
        
        result = await self.session.execute(query)
        permissions = result.scalars().all()
        
        return PermissionListResponse(
            permissions=[PermissionResponse.model_validate(p) for p in permissions],
            total=len(permissions)
        )
    
    async def get_permission(
        self,
        user_id: uuid.UUID,
        capability_id: str,
        action: PermissionAction,
        scope: PermissionScope = PermissionScope.USER,
        scope_id: Optional[str] = None
    ) -> Optional[PermissionResponse]:
        """Get a specific permission."""
        result = await self.session.execute(
            select(Permission).where(
                Permission.user_id == user_id,
                Permission.capability_id == capability_id,
                Permission.action == action,
                Permission.scope == scope,
                Permission.scope_id == scope_id,
            )
        )
        permission = result.scalar_one_or_none()
        
        if not permission:
            return None
        
        return PermissionResponse.model_validate(permission)
    
    async def check_and_enforce(
        self,
        user_id: uuid.UUID,
        capability_id: str,
        action: PermissionAction,
        scope: PermissionScope = PermissionScope.USER,
        scope_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> PermissionCheckResponse:
        """
        Check permission and raise if denied.
        Use this for enforcing permissions before executing actions.
        """
        request = PermissionCheckRequest(
            capability_id=capability_id,
            action=action,
            scope=scope,
            scope_id=scope_id,
            context=context
        )
        
        response = await self.check_permission(user_id, request)
        
        if response.decision == PermissionDecision.DENIED:
            raise PermissionError(
                f"Permission denied: {response.reason}",
                capability_id=capability_id,
                action=action.value,
                decision="denied"
            )
        elif response.decision == PermissionDecision.REQUIRES_CONFIRMATION:
            # In a real implementation, this would trigger a confirmation flow
            # For Phase 1, we'll allow but log the requirement
            pass
        
        return response
    
    def _get_default_decision(self, action: PermissionAction) -> PermissionDecision:
        """Get default decision based on action class and policy."""
        # Actions that require confirmation by default
        if action in (PermissionAction.EXTERNAL_ACTION, PermissionAction.REVERSIBLE_LOCAL_CHANGE):
            if "external_action" in self.settings.permissions.require_confirmation_for:
                return PermissionDecision.REQUIRES_CONFIRMATION
            if "irreversible_change" in self.settings.permissions.require_confirmation_for and action == PermissionAction.REVERSIBLE_LOCAL_CHANGE:
                return PermissionDecision.REQUIRES_CONFIRMATION
        
        # Prohibited actions are always denied
        if action == PermissionAction.PROHIBITED:
            return PermissionDecision.DENIED
        
        # Answer-only and read-only are allowed by default
        if action in (PermissionAction.ANSWER_ONLY, PermissionAction.READ_ONLY):
            return PermissionDecision.ALLOWED
        
        # Default policy
        if self.settings.permissions.default_policy == "allow":
            return PermissionDecision.ALLOWED
        
        return PermissionDecision.DENIED
    
    async def _get_capability(self, capability_id: str) -> Optional[Capability]:
        """Get capability by ID."""
        result = await self.session.execute(
            select(Capability).where(Capability.name == capability_id)
        )
        return result.scalar_one_or_none()
    
    async def _get_explicit_permission(
        self,
        user_id: uuid.UUID,
        capability_id: str,
        action: PermissionAction,
        scope: PermissionScope,
        scope_id: Optional[str]
    ) -> Optional[Permission]:
        """Get explicit permission grant."""
        # Check exact match first
        result = await self.session.execute(
            select(Permission).where(
                Permission.user_id == user_id,
                Permission.capability_id == capability_id,
                Permission.action == action,
                Permission.scope == scope,
                Permission.scope_id == scope_id,
            )
        )
        permission = result.scalar_one_or_none()
        
        if permission:
            return permission
        
        # Check broader scopes (global > user > session > task)
        if scope != PermissionScope.GLOBAL:
            result = await self.session.execute(
                select(Permission).where(
                    Permission.user_id == user_id,
                    Permission.capability_id == capability_id,
                    Permission.action == action,
                    Permission.scope == PermissionScope.GLOBAL,
                    Permission.scope_id.is_(None),
                )
            )
            return result.scalar_one_or_none()
        
        return None
    
    def _build_response(
        self,
        permission: Permission,
        request: PermissionCheckRequest
    ) -> PermissionCheckResponse:
        """Build permission check response from permission record."""
        return PermissionCheckResponse(
            decision=permission.decision,
            reason=permission.reason,
            capability_id=request.capability_id,
            action=request.action,
            scope=request.scope,
            scope_id=request.scope_id,
            requires_confirmation=permission.decision == PermissionDecision.REQUIRES_CONFIRMATION,
            confirmation_message="Please confirm this action" if permission.decision == PermissionDecision.REQUIRES_CONFIRMATION else None,
        )