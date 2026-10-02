"""Ruby Memory - Models"""

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, ConfigDict


class MemoryKind(str, Enum):
    SESSION = "session"
    DURABLE = "durable"
    PROJECT = "project"
    PREFERENCE = "preference"
    FACT = "fact"
    CONTEXT = "context"


class MemorySource(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"
    EXTERNAL = "external"


class MemoryCreate(BaseModel):
    kind: MemoryKind
    source: MemorySource
    key: Optional[str] = Field(None, max_length=255)
    value: Dict[str, Any]
    confidence: int = Field(100, ge=0, le=100)
    scope: Optional[str] = Field(None, max_length=100)
    tags: Optional[List[str]] = None
    expires_at: Optional[datetime] = None
    provenance: Optional[Dict[str, Any]] = None


class MemoryUpdate(BaseModel):
    value: Optional[Dict[str, Any]] = None
    confidence: Optional[int] = Field(None, ge=0, le=100)
    scope: Optional[str] = Field(None, max_length=100)
    tags: Optional[List[str]] = None
    expires_at: Optional[datetime] = None


class MemoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: uuid.UUID
    user_id: uuid.UUID
    task_id: Optional[uuid.UUID]
    kind: MemoryKind
    source: MemorySource
    key: Optional[str]
    value: Dict[str, Any]
    confidence: int
    scope: Optional[str]
    tags: Optional[List[str]]
    expires_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    provenance: Optional[Dict[str, Any]]


class MemoryListResponse(BaseModel):
    memories: List[MemoryResponse]
    total: int


class MemorySearchRequest(BaseModel):
    query: Optional[str] = None
    kind: Optional[MemoryKind] = None
    source: Optional[MemorySource] = None
    scope: Optional[str] = None
    tags: Optional[List[str]] = None
    limit: int = Field(20, ge=1, le=100)
    offset: int = Field(0, ge=0)


class ContextBuildRequest(BaseModel):
    task_id: Optional[uuid.UUID] = None
    max_items: int = Field(50, ge=1, le=200)
    include_kinds: Optional[List[MemoryKind]] = None
    scopes: Optional[List[str]] = None
    min_confidence: int = Field(50, ge=0, le=100)


class ContextResponse(BaseModel):
    system_policy: str
    task_context: Optional[Dict[str, Any]]
    memories: List[MemoryResponse]
    capabilities: List[Dict[str, Any]]
    permissions: Dict[str, Any]
    built_at: datetime