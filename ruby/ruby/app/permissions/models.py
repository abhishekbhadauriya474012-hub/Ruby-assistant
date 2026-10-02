"""Ruby Permissions - Models"""

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, ConfigDict


class PermissionAction(str, Enum):
    ANSWER_ONLY = "answer_only"
    READ_ONLY = "read_only"
    REVERSIBLE_LOCAL_CHANGE = "reversible_local_change"
    EXTERNAL_ACTION = "external_action"
    PROHIBITED = "prohibited"


class PermissionScope(str, Enum):
    GLOBAL = "global"
    USER = "user"
    SESSION = "session"
    TASK = "task"


class PermissionDecision(str, Enum):
    ALLOWED = "allowed"
    DENIED = "denied"
    REQUIRES_CONFIRMATION = "requires_confirmation"


class PermissionCheckRequest(BaseModel):
    capability_id: str
    action: PermissionAction
    scope: PermissionScope = PermissionScope.USER
    scope_id: Optional[str] = None
    context: Optional[Dict[str, Any]] = None


class PermissionCheckResponse(BaseModel):
    decision: PermissionDecision
    reason: Optional[str] = None
    capability_id: str
    action: PermissionAction
    scope: PermissionScope
    scope_id: Optional[str] = None
    requires_confirmation: bool = False
    confirmation_message: Optional[str] = None


class PermissionGrantRequest(BaseModel):
    capability_id: str
    action: PermissionAction
    scope: PermissionScope = PermissionScope.USER
    scope_id: Optional[str] = None
    decision: PermissionDecision = PermissionDecision.ALLOWED
    reason: Optional[str] = None
    expires_at: Optional[datetime] = None


class PermissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: uuid.UUID
    user_id: uuid.UUID
    capability_id: str
    action: PermissionAction
    scope: PermissionScope
    scope_id: Optional[str]
    decision: PermissionDecision
    reason: Optional[str]
    granted_by: Optional[uuid.UUID]
    expires_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class PermissionListResponse(BaseModel):
    permissions: List[PermissionResponse]
    total: int