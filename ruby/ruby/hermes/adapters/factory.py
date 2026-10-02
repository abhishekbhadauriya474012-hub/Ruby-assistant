"""Ruby Hermes Adapter Factory"""

from typing import Optional
from ruby.config.settings import get_settings
from ruby.hermes.adapters.base import HermesAdapter, MockHermesAdapter
from ruby.hermes.adapters.real_hermes import RealHermesAdapter
from ruby.hermes.adapters.nemotron import NemotronModelClient
from ruby.hermes.adapters.model import ModelClient, ModelConfig, ModelProvider


_hermes_adapter: Optional[HermesAdapter] = None
_model_client: Optional["ModelClient"] = None


def get_hermes_adapter() -> HermesAdapter:
    """Get the Hermes adapter instance (singleton)."""
    global _hermes_adapter
    if _hermes_adapter is None:
        _hermes_adapter = create_hermes_adapter()
    return _hermes_adapter


def create_hermes_adapter() -> HermesAdapter:
    """Create a Hermes adapter based on configuration."""
    settings = get_settings()
    
    if not settings.hermes.enabled:
        return MockHermesAdapter()
    
    # Create real Hermes adapter with subprocess-based execution
    return RealHermesAdapter(
        command=settings.hermes.command,
        timeout_seconds=settings.hermes.timeout_seconds,
        max_retries=settings.hermes.max_retries,
    )


async def close_hermes_adapter() -> None:
    """Close the Hermes adapter."""
    global _hermes_adapter
    if _hermes_adapter:
        await _hermes_adapter.close()
        _hermes_adapter = None


def get_model_client() -> "ModelClient":
    """Get the model client instance (singleton)."""
    global _model_client
    if _model_client is None:
        _model_client = create_model_client()
    return _model_client


def create_model_client() -> "ModelClient":
    """Create a model client based on configuration."""
    settings = get_settings()
    
    config = ModelConfig(
        provider=ModelProvider(settings.model.provider),
        model_id=settings.model.model_id,
        api_key=settings.model.api_key,
        base_url=settings.model.base_url,
        max_tokens=settings.model.max_tokens,
        temperature=settings.model.temperature,
        timeout_seconds=settings.model.timeout_seconds,
    )
    
    if settings.model.provider == "nemotron":
        from ruby.hermes.adapters.nemotron import NemotronModelClient
        return NemotronModelClient(config)
    
    # For other providers, use mock
    from ruby.hermes.adapters.mock_model import MockModelClient
    return MockModelClient(config)


async def close_model_client() -> None:
    """Close the model client."""
    global _model_client
    if _model_client:
        await _model_client.close()
        _model_client = None