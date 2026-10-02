"""Ruby Capabilities - Models"""

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, ConfigDict


class CapabilityStatus(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    DEPRECATED = "deprecated"
    MAINTENANCE = "maintenance"


class CapabilityRiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class CapabilityHealth(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


class CapabilityCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9_.-]+$")
    display_name: str = Field(..., min_length=1, max_length=255)
    version: str = Field(..., min_length=1, max_length=50)
    description: Optional[str] = None
    status: CapabilityStatus = CapabilityStatus.ACTIVE
    required_actions: Optional[List[str]] = None
    required_scopes: Optional[List[str]] = None
    requires_credentials: bool = False
    credential_types: Optional[List[str]] = None
    risk_level: CapabilityRiskLevel = CapabilityRiskLevel.LOW
    config_schema: Optional[Dict[str, Any]] = None
    default_config: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None
    documentation_url: Optional[str] = Field(None, max_length=500)


class CapabilityUpdate(BaseModel):
    display_name: Optional[str] = Field(None, min_length=1, max_length=255)
    version: Optional[str] = Field(None, min_length=1, max_length=50)
    description: Optional[str] = None
    status: Optional[CapabilityStatus] = None
    required_actions: Optional[List[str]] = None
    required_scopes: Optional[List[str]] = None
    requires_credentials: Optional[bool] = None
    credential_types: Optional[List[str]] = None
    risk_level: Optional[CapabilityRiskLevel] = None
    health_status: Optional[str] = None
    config_schema: Optional[Dict[str, Any]] = None
    default_config: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None
    documentation_url: Optional[str] = Field(None, max_length=500)


class CapabilityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: uuid.UUID
    name: str
    display_name: str
    version: str
    description: Optional[str]
    status: CapabilityStatus
    required_actions: Optional[List[str]]
    required_scopes: Optional[List[str]]
    requires_credentials: bool
    credential_types: Optional[List[str]]
    risk_level: CapabilityRiskLevel
    health_status: str
    health_checked_at: Optional[datetime]
    config_schema: Optional[Dict[str, Any]]
    default_config: Optional[Dict[str, Any]]
    tags: Optional[List[str]]
    documentation_url: Optional[str]
    created_at: datetime
    updated_at: datetime


class CapabilityListResponse(BaseModel):
    capabilities: List[CapabilityResponse]
    total: int


class CapabilityHealthCheck(BaseModel):
    capability_id: str
    status: CapabilityHealth
    message: Optional[str] = None
    details: Optional[Dict[str, Any]] = None
    checked_at: datetime