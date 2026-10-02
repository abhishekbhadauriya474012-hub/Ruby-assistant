"""Ruby Mock Model Client"""

from typing import Any, Dict, List, Optional, AsyncGenerator
from ruby.hermes.adapters.model import (
    ModelClient,
    ModelProvider,
    ModelMessage,
    ModelResponse,
    ModelStreamChunk,
    ModelFinishReason,
    ModelConfig,
)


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
        
        # If tools are provided, mock a tool call
        if tools and len(tools) > 0:
            return ModelResponse(
                content=None,
                tool_calls=[{
                    "id": "call_mock_1",
                    "name": tools[0]["function"]["name"],
                    "arguments": {}
                }],
                finish_reason=ModelFinishReason.TOOL_CALLS,
                usage={"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
                model=self._config.model_id
            )
        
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