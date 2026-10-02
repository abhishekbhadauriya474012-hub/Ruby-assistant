"""Ruby Devices - Models"""

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, ConfigDict


class DeviceType(str, Enum):
    DESKTOP = "desktop"
    ANDROID = "android"
    IOS = "ios"
    WEB = "web"
    IOT = "iot"
    SERVER = "server"


class DeviceStatus(str, Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    UNAUTHORIZED = "unauthorized"
    ERROR = "error"


class DeviceRegister(BaseModel):
    device_id: str = Field(..., min_length=1, max_length=255)
    name: str = Field(..., min_length=1, max_length=255)
    device_type: DeviceType
    platform: Optional[str] = Field(None, max_length=100)
    platform_version: Optional[str] = Field(None, max_length=100)
    app_version: Optional[str] = Field(None, max_length=50)
    capabilities: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class DeviceUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    platform: Optional[str] = Field(None, max_length=100)
    platform_version: Optional[str] = Field(None, max_length=100)
    app_version: Optional[str] = Field(None, max_length=50)
    capabilities: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None
    status: Optional[DeviceStatus] = None


class DeviceHeartbeat(BaseModel):
    device_id: str
    status: DeviceStatus = DeviceStatus.ONLINE
    capabilities: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class DeviceAuth(BaseModel):
    device_id: str
    auth_token: str


class DeviceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: uuid.UUID
    user_id: uuid.UUID
    device_id: str
    name: str
    device_type: DeviceType
    platform: Optional[str]
    platform_version: Optional[str]
    app_version: Optional[str]
    status: DeviceStatus
    capabilities: Optional[List[str]]
    last_seen_at: Optional[datetime]
    last_heartbeat_at: Optional[datetime]
    metadata: Optional[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime


class DeviceListResponse(BaseModel):
    devices: List[DeviceResponse]
    total: int


class DeviceAuthResponse(BaseModel):
    device: DeviceResponse
    auth_token: str