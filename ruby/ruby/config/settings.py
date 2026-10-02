"""Ruby Configuration Settings"""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional
from functools import lru_cache

import yaml
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseModel):
    host: str = "localhost"
    port: int = 5432
    username: str = "ruby"
    password: str = "ruby_dev_password"
    name: str = "ruby"
    pool_size: int = 10
    max_overflow: int = 20
    pool_timeout: int = 30
    echo: bool = False

    @property
    def url(self) -> str:
        return f"postgresql+asyncpg://{self.username}:{self.password}@{self.host}:{self.port}/{self.name}"

    @property
    def sync_url(self) -> str:
        return f"postgresql://{self.username}:{self.password}@{self.host}:{self.port}/{self.name}"


class RedisSettings(BaseModel):
    host: str = "localhost"
    port: int = 6379
    password: Optional[str] = None
    db: int = 0
    max_connections: int = 50
    socket_timeout: int = 5
    socket_connect_timeout: int = 5

    @property
    def url(self) -> str:
        if self.password:
            return f"redis://:{self.password}@{self.host}:{self.port}/{self.db}"
        return f"redis://{self.host}:{self.port}/{self.db}"


class AuthSettings(BaseModel):
    secret_key: str = "CHANGE_ME_IN_PRODUCTION_USE_STRONG_RANDOM_KEY"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    bcrypt_rounds: int = 12


class APISettings(BaseModel):
    prefix: str = "/api/v1"
    cors_origins: List[str] = Field(default_factory=lambda: [
        "http://localhost:3000",
        "http://localhost:8080",
        "tauri://localhost"
    ])
    rate_limit_requests: int = 100
    rate_limit_window_seconds: int = 60


class TaskSettings(BaseModel):
    default_timeout_seconds: int = 300
    max_timeout_seconds: int = 3600
    default_max_retries: int = 3
    max_tool_calls_per_task: int = 50
    max_token_budget: int = 100000
    max_result_size_bytes: int = 1048576
    cleanup_interval_seconds: int = 60
    default_max_turns: int = 10


class PermissionSettings(BaseModel):
    default_policy: str = "deny"
    require_confirmation_for: List[str] = Field(default_factory=lambda: [
        "external_action",
        "irreversible_change"
    ])
    action_classes: List[str] = Field(default_factory=lambda: [
        "answer_only",
        "read_only",
        "reversible_local_change",
        "external_action",
        "prohibited"
    ])


class CapabilitySettings(BaseModel):
    registry_refresh_interval_seconds: int = 60
    health_check_interval_seconds: int = 30


class DeviceSettings(BaseModel):
    heartbeat_timeout_seconds: int = 120
    cleanup_offline_after_seconds: int = 3600


class MemorySettings(BaseModel):
    max_session_context_items: int = 50
    max_durable_memory_items: int = 1000
    memory_ttl_days: int = 90
    embedding_model: str = "text-embedding-3-small"
    similarity_threshold: float = 0.75


class EventSettings(BaseModel):
    max_event_payload_size_bytes: int = 1048576
    event_retention_days: int = 30
    processing_batch_size: int = 100


class NotificationSettings(BaseModel):
    max_notifications_per_user: int = 1000
    default_priority: str = "normal"
    channels: List[str] = Field(default_factory=lambda: ["in_app", "desktop"])


class HermesSettings(BaseModel):
    enabled: bool = False
    command: str = "hermes"
    timeout_seconds: int = 300
    max_retries: int = 0


class ModelSettings(BaseModel):
    provider: str = "nemotron"
    model_id: str = "nemotron-3-ultra-550b-a55b"
    api_key: Optional[str] = None
    base_url: str = "https://integrate.api.nvidia.com/v1"
    max_tokens: int = 4096
    temperature: float = 0.7
    timeout_seconds: int = 120


class LoggingSettings(BaseModel):
    level: str = "INFO"
    format: str = "json"
    output: str = "stdout"
    audit_log_file: str = "logs/audit.log"
    error_log_file: str = "logs/error.log"


class MonitoringSettings(BaseModel):
    health_check_interval_seconds: int = 30
    metrics_enabled: bool = True
    tracing_enabled: bool = False


class AppSettings(BaseModel):
    name: str = "ruby"
    version: str = "1.0.0"
    environment: str = "development"
    debug: bool = True
    host: str = "0.0.0.0"
    port: int = 8000


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        env_nested_delimiter="__",
    )

    app: AppSettings = Field(default_factory=AppSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    api: APISettings = Field(default_factory=APISettings)
    tasks: TaskSettings = Field(default_factory=TaskSettings)
    permissions: PermissionSettings = Field(default_factory=PermissionSettings)
    capabilities: CapabilitySettings = Field(default_factory=CapabilitySettings)
    devices: DeviceSettings = Field(default_factory=DeviceSettings)
    memory: MemorySettings = Field(default_factory=MemorySettings)
    events: EventSettings = Field(default_factory=EventSettings)
    notifications: NotificationSettings = Field(default_factory=NotificationSettings)
    hermes: HermesSettings = Field(default_factory=HermesSettings)
    model: ModelSettings = Field(default_factory=ModelSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    monitoring: MonitoringSettings = Field(default_factory=MonitoringSettings)

    @classmethod
    def from_yaml(cls, yaml_path: str) -> "Settings":
        """Load settings from YAML file and override with environment variables."""
        with open(yaml_path, "r") as f:
            yaml_data = yaml.safe_load(f) or {}

        # Flatten nested dict for pydantic-settings
        flat_data = {}
        for key, value in yaml_data.items():
            if isinstance(value, dict):
                for sub_key, sub_value in value.items():
                    flat_data[f"{key}__{sub_key}"] = sub_value
            else:
                flat_data[key] = value

        # Create instance with YAML data, env vars will override
        return cls(**flat_data)


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    yaml_path = os.getenv("RUBY_CONFIG_PATH", "config/settings.yaml")
    if os.path.exists(yaml_path):
        return Settings.from_yaml(yaml_path)
    return Settings()