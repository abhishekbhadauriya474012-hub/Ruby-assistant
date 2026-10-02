"""Ruby Model Abstraction - Provider-agnostic interface"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, AsyncGenerator
from dataclasses import dataclass
from enum import Enum
import uuid


class ModelRole(str, Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class ModelFinishReason(str, Enum):
    STOP = "stop"
    LENGTH = "length"
    TOOL_CALLS = "tool_calls"
    CONTENT_FILTER = "content_filter"
    ERROR = "error"


@dataclass
class ModelMessage:
    """A message in the conversation."""
    role: ModelRole
    content: str
    name: Optional[str] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None
    tool_call_id: Optional[str] = None


@dataclass
class ModelToolCall:
    """A tool call from the model."""
    id: str
    name: str
    arguments: Dict[str, Any]


@dataclass
class ModelResponse:
    """Response from the model."""
    content: Optional[str] = None
    tool_calls: Optional[List[ModelToolCall]] = None
    finish_reason: ModelFinishReason = ModelFinishReason.STOP
    usage: Optional[Dict[str, int]] = None  # prompt_tokens, completion_tokens, total_tokens
    model: Optional[str] = None


@dataclass
class ModelStreamChunk:
    """A chunk of a streaming response."""
    content: Optional[str] = None
    tool_calls: Optional[List[ModelToolCall]] = None
    finish_reason: Optional[ModelFinishReason] = None
    usage: Optional[Dict[str, int]] = None


class ModelProvider(str, Enum):
    NEMOTRON = "nemotron"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    LOCAL = "local"


class ModelClient(ABC):
    """Abstract base class for model clients."""
    
    @abstractmethod
    async def complete(
        self,
        messages: List[ModelMessage],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> ModelResponse:
        """Generate a completion."""
        pass
    
    @abstractmethod
    async def stream_complete(
        self,
        messages: List[ModelMessage],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> AsyncGenerator[ModelStreamChunk, None]:
        """Generate a streaming completion."""
        pass
    
    @abstractmethod
    async def health_check(self) -> bool:
        """Check if the model service is healthy."""
        pass
    
    @abstractmethod
    async def close(self) -> None:
        """Close the client connection."""
        pass
    
    @property
    @abstractmethod
    def provider(self) -> ModelProvider:
        """Return the provider identifier."""
        pass
    
    @property
    @abstractmethod
    def model_id(self) -> str:
        """Return the model identifier."""
        pass


@dataclass
class ModelConfig:
    """Configuration for a model client."""
    provider: ModelProvider
    model_id: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    max_tokens: int = 4096
    temperature: float = 0.7
    timeout_seconds: int = 120
    extra_params: Optional[Dict[str, Any]] = None


class ModelClientFactory:
    """Factory for creating model clients."""
    
    _clients: Dict[str, ModelClient] = {}
    
    @classmethod
    def register_client(cls, name: str, client: ModelClient) -> None:
        """Register a model client."""
        cls._clients[name] = client
    
    @classmethod
    def get_client(cls, name: str) -> Optional[ModelClient]:
        """Get a registered model client."""
        return cls._clients.get(name)
    
    @classmethod
    async def create_client(cls, config: ModelConfig) -> ModelClient:
        """Create a model client based on configuration."""
        # For Phase 1, we'll create a mock client
        # In Phase 2, we'll implement real clients for each provider
        from ruby.hermes.adapters.mock_model import MockModelClient
        return MockModelClient(config)


class MockModelClient(ModelClient):
    """Mock model client for development/testing."""
    
    def __init__(self, config: ModelConfig):
        self._config = config
    
    @property
    def provider(self) -> ModelProvider:
        return self._config.provider
    
    @property
    def model_id(self) -> str:
        return self._config.model_id
    
    async def complete(
        self,
        messages: List[ModelMessage],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> ModelResponse:
        """Mock completion."""
        # Simple mock response based on last message
        last_message = messages[-1] if messages else None
        content = f"Mock response to: {last_message.content if last_message else 'empty'}"
        
        return ModelResponse(
            content=content,
            finish_reason=ModelFinishReason.STOP,
            usage={"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            model=self._config.model_id
        )
    
    async def stream_complete(
        self,
        messages: List[ModelMessage],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> AsyncGenerator[ModelStreamChunk, None]:
        """Mock streaming completion."""
        yield ModelStreamChunk(content="Mock ")
        yield ModelStreamChunk(content="streaming ")
        yield ModelStreamChunk(content="response", finish_reason=ModelFinishReason.STOP)
    
    async def health_check(self) -> bool:
        """Mock health check."""
        return True
    
    async def close(self) -> None:
        """Close mock client."""
        pass