"""Nemotron Model Client - NVIDIA Nemotron 3 Ultra Integration"""

import asyncio
import json
import uuid
from typing import Any, Dict, List, Optional, AsyncGenerator, Union
from dataclasses import dataclass
import httpx
import structlog

from ruby.hermes.adapters.model import (
    ModelClient,
    ModelProvider,
    ModelMessage,
    ModelResponse,
    ModelStreamChunk,
    ModelFinishReason,
    ModelConfig,
    ModelRole,
    ModelToolCall,
)

logger = structlog.get_logger(__name__)


class NemotronAPIError(Exception):
    """Exception raised for Nemotron API errors."""
    def __init__(self, message: str, status_code: int = 500, response_data: Optional[Dict] = None):
        super().__init__(message)
        self.status_code = status_code
        self.response_data = response_data or {}


class NemotronModelClient(ModelClient):
    """Nemotron 3 Ultra model client using NVIDIA's API."""
    
    def __init__(self, config: ModelConfig):
        self._config = config
        self._client: Optional[httpx.AsyncClient] = None
        self._closed = False
        
        # Validate configuration
        if config.provider != ModelProvider.NEMOTRON:
            raise ValueError(f"NemotronModelClient only supports NEMOTRON provider, got {config.provider}")
        
        if not config.api_key:
            raise ValueError("Nemotron API key is required")
        
        if not config.base_url:
            config.base_url = "https://integrate.api.nvidia.com/v1"
    
    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self._config.base_url,
                timeout=httpx.Timeout(self._config.timeout_seconds),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self._config.api_key}",
                },
            )
        return self._client
    
    def _convert_messages(self, messages: List[ModelMessage]) -> List[Dict[str, Any]]:
        """Convert internal messages to Nemotron API format."""
        nemotron_messages = []
        for msg in messages:
            msg_dict = {
                "role": msg.role.value,
                "content": msg.content,
            }
            if msg.name:
                msg_dict["name"] = msg.name
            if msg.tool_calls:
                msg_dict["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.arguments),
                        },
                    }
                    for tc in msg.tool_calls
                ]
            if msg.tool_call_id:
                msg_dict["tool_call_id"] = msg.tool_call_id
            nemotron_messages.append(msg_dict)
        return nemotron_messages
    
    def _convert_tools(self, tools: Optional[List[Dict[str, Any]]]) -> Optional[List[Dict[str, Any]]]:
        """Convert tools to Nemotron format."""
        if not tools:
            return None
        return tools
    
    async def _request_with_retry(
        self,
        endpoint: str,
        payload: Dict[str, Any],
        stream: bool = False,
    ) -> Union[Dict[str, Any], AsyncGenerator[Dict[str, Any], None]]:
        """Make HTTP request with retry logic."""
        client = await self._get_client()
        
        max_retries = 3
        for attempt in range(3):
            try:
                if stream:
                    return self._stream_request(client, endpoint, payload)
                
                response = await client.post(
                    endpoint,
                    json=payload,
                    timeout=httpx.Timeout(self._config.timeout_seconds),
                )
                response.raise_for_status()
                return response.json()
                
            except httpx.TimeoutException as e:
                if attempt == 2:
                    raise NemotronAPIError(f"Nemotron request timeout after 3 retries", 504)
                await asyncio.sleep(2 ** attempt)
            except httpx.HTTPStatusError as e:
                if e.response.status_code >= 500:
                    if attempt == 2:
                        raise NemotronAPIError(
                            f"Nemotron server error: {e.response.status_code}",
                            e.response.status_code,
                            e.response.json() if e.response.content else {}
                        )
                    await asyncio.sleep(2 ** attempt)
                else:
                    raise NemotronAPIError(
                        f"Nemotron client error: {e.response.status_code}",
                        e.response.status_code,
                        e.response.json() if e.response.content else {}
                    )
            except Exception as e:
                if attempt == 2:
                    raise NemotronAPIError(f"Nemotron request failed: {str(e)}", 500)
                await asyncio.sleep(2 ** attempt)
        
        raise NemotronAPIError("Max retries exceeded", 500)
    
    async def _stream_request(
        self,
        client: httpx.AsyncClient,
        endpoint: str,
        payload: Dict[str, Any],
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Stream response from Nemotron."""
        async with client.stream(
            "POST",
            endpoint,
            json={**payload, "stream": True},
            timeout=httpx.Timeout(self._config.timeout_seconds),
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data = line[6:]
                    if data.strip() == "[DONE]":
                        break
                    try:
                        yield json.loads(data)
                    except json.JSONDecodeError:
                        continue
    
    async def complete(
        self,
        messages: List[ModelMessage],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> ModelResponse:
        """Generate a completion."""
        if self._closed:
            raise RuntimeError("Client is closed")
        
        # Prepare payload
        payload = {
            "model": self._config.model_id,
            "messages": self._convert_messages(messages),
            "temperature": temperature,
            "max_tokens": max_tokens or self._config.max_tokens,
        }
        
        if tools:
            payload["tools"] = self._convert_tools(tools)
            payload["tool_choice"] = "auto"
        
        # Add any extra parameters
        if self._config.extra_params:
            payload.update(self._config.extra_params)
        
        # Override with any kwargs
        payload.update(kwargs)
        
        try:
            response_data = await self._request_with_retry("/chat/completions", payload, stream=False)
            
            # Parse response
            choice = response_data.get("choices", [{}])[0]
            message = choice.get("message", {})
            
            # Parse tool calls if present
            tool_calls = None
            if message.get("tool_calls"):
                tool_calls = [
                    ModelToolCall(
                        id=tc["id"],
                        name=tc["function"]["name"],
                        arguments=json.loads(tc["function"]["arguments"]),
                    )
                    for tc in message["tool_calls"]
                ]
            
            finish_reason = ModelFinishReason.STOP
            if choice.get("finish_reason"):
                try:
                    finish_reason = ModelFinishReason(choice["finish_reason"])
                except ValueError:
                    finish_reason = ModelFinishReason.ERROR
            
            usage = response_data.get("usage", {})
            
            return ModelResponse(
                content=message.get("content"),
                tool_calls=tool_calls,
                finish_reason=finish_reason,
                usage={
                    "prompt_tokens": usage.get("prompt_tokens", 0),
                    "completion_tokens": usage.get("completion_tokens", 0),
                    "total_tokens": usage.get("total_tokens", 0),
                },
                model=response_data.get("model", self._config.model_id),
            )
            
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                raise NemotronAPIError("Invalid API key", 401)
            elif e.response.status_code == 429:
                raise NemotronAPIError("Rate limited", 429)
            raise NemotronAPIError(f"API error: {e.response.status_code}", e.response.status_code)
        except Exception as e:
            logger.error("Nemotron completion failed", error=str(e))
            raise NemotronAPIError(f"Completion failed: {str(e)}", 500)
    
    async def stream_complete(
        self,
        messages: List[ModelMessage],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> AsyncGenerator[ModelStreamChunk, None]:
        """Generate a streaming completion."""
        if self._closed:
            raise RuntimeError("Client is closed")
        
        # Prepare payload
        payload = {
            "model": self._config.model_id,
            "messages": self._convert_messages(messages),
            "temperature": temperature,
            "max_tokens": max_tokens or self._config.max_tokens,
            "stream": True,
        }
        
        if tools:
            payload["tools"] = self._convert_tools(tools)
            payload["tool_choice"] = "auto"
        
        if self._config.extra_params:
            payload.update(self._config.extra_params)
        payload.update(kwargs)
        
        try:
            async for chunk_data in self._stream_request("/chat/completions", payload):
                choice = chunk_data.get("choices", [{}])[0]
                delta = choice.get("delta", {})
                
                content = delta.get("content")
                tool_calls = None
                
                if delta.get("tool_calls"):
                    tool_calls = [
                        ModelToolCall(
                            id=tc["id"],
                            name=tc["function"]["name"],
                            arguments=json.loads(tc["function"]["arguments"]),
                        )
                        for tc in delta["tool_calls"]
                    ]
                
                finish_reason = None
                if choice.get("finish_reason"):
                    try:
                        finish_reason = ModelFinishReason(choice["finish_reason"])
                    except ValueError:
                        finish_reason = ModelFinishReason.ERROR
                
                usage = chunk_data.get("usage")
                
                yield ModelStreamChunk(
                    content=content,
                    tool_calls=tool_calls,
                    finish_reason=finish_reason,
                    usage=usage,
                )
                
        except Exception as e:
            logger.error("Nemotron streaming failed", error=str(e))
            yield ModelStreamChunk(
                content=None,
                finish_reason=ModelFinishReason.ERROR,
            )
    
    async def health_check(self) -> bool:
        """Check if the Nemotron service is healthy."""
        try:
            client = await self._get_client()
            response = await client.get("/models", timeout=10.0)
            return response.status_code == 200
        except Exception:
            return False
    
    async def close(self) -> None:
        """Close the client connection."""
        if self._client and not self._closed:
            await self._client.aclose()
            self._closed = True
            logger.info("Nemotron client closed")
    
    @property
    def provider(self) -> ModelProvider:
        return self._config.provider
    
    @property
    def model_id(self) -> str:
        return self._config.model_id