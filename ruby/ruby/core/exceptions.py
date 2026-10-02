"""Ruby Core Exceptions"""

from typing import Any, Dict, Optional, List
from pydantic import BaseModel


class RubyError(Exception):
    """Base exception for all Ruby errors."""
    
    def __init__(
        self,
        message: str,
        code: str = "RUBY_ERROR",
        details: Optional[Dict[str, Any]] = None,
        status_code: int = 500
    ):
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}
        self.status_code = status_code
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "details": self.details
            }
        }


class ValidationError(RubyError):
    """Raised when input validation fails."""
    
    def __init__(
        self,
        message: str,
        field_errors: Optional[List[Dict[str, Any]]] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            code="VALIDATION_ERROR",
            details=details or {},
            status_code=400
        )
        self.field_errors = field_errors or []


class AuthenticationError(RubyError):
    """Raised when authentication fails."""
    
    def __init__(
        self,
        message: str = "Authentication required",
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            code="AUTHENTICATION_ERROR",
            details=details or {},
            status_code=401
        )


class AuthorizationError(RubyError):
    """Raised when authorization fails."""
    
    def __init__(
        self,
        message: str = "Permission denied",
        required_permission: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            code="AUTHORIZATION_ERROR",
            details=details or {},
            status_code=403
        )
        self.required_permission = required_permission


class NotFoundError(RubyError):
    """Raised when a resource is not found."""
    
    def __init__(
        self,
        message: str = "Resource not found",
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            code="NOT_FOUND",
            details=details or {},
            status_code=404
        )
        self.resource_type = resource_type
        self.resource_id = resource_id


class ConflictError(RubyError):
    """Raised when a resource conflict occurs."""
    
    def __init__(
        self,
        message: str = "Resource conflict",
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            code="CONFLICT_ERROR",
            details=details or {},
            status_code=409
        )


class RateLimitError(RubyError):
    """Raised when rate limit is exceeded."""
    
    def __init__(
        self,
        message: str = "Rate limit exceeded",
        retry_after: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            code="RATE_LIMIT_EXCEEDED",
            details=details or {},
            status_code=429
        )
        self.retry_after = retry_after


class TaskError(RubyError):
    """Raised when a task operation fails."""
    
    def __init__(
        self,
        message: str,
        task_id: Optional[str] = None,
        task_status: Optional[str] = None,
        code: str = "TASK_ERROR",
        details: Optional[Dict[str, Any]] = None,
        status_code: int = 400
    ):
        super().__init__(message, code, details, status_code)
        self.task_id = task_id
        self.task_status = task_status


class TaskNotFoundError(NotFoundError):
    """Raised when a task is not found."""
    
    def __init__(self, task_id: str):
        super().__init__(
            message=f"Task not found: {task_id}",
            resource_type="task",
            resource_id=task_id
        )


class TaskTimeoutError(TaskError):
    """Raised when a task times out."""
    
    def __init__(self, task_id: str, timeout_seconds: int):
        super().__init__(
            message=f"Task {task_id} timed out after {timeout_seconds} seconds",
            task_id=task_id,
            code="TASK_TIMEOUT",
            status_code=408
        )


class TaskCancelledError(TaskError):
    """Raised when a task is cancelled."""
    
    def __init__(self, task_id: str, reason: Optional[str] = None):
        super().__init__(
            message=f"Task {task_id} was cancelled" + (f": {reason}" if reason else ""),
            task_id=task_id,
            code="TASK_CANCELLED",
            status_code=409
        )


class BudgetExceededError(TaskError):
    """Raised when a task exceeds its budget."""
    
    def __init__(
        self,
        task_id: str,
        budget_type: str,
        limit: int,
        used: int
    ):
        super().__init__(
            message=f"Task {task_id} exceeded {budget_type} budget: {used}/{limit}",
            task_id=task_id,
            code="BUDGET_EXCEEDED",
            status_code=402
        )
        self.budget_type = budget_type
        self.limit = limit
        self.used = used


class PermissionError(RubyError):
    """Raised when a permission check fails."""
    
    def __init__(
        self,
        message: str,
        capability_id: Optional[str] = None,
        action: Optional[str] = None,
        decision: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            code="PERMISSION_ERROR",
            details=details or {},
            status_code=403
        )
        self.capability_id = capability_id
        self.action = action
        self.decision = decision


class CapabilityError(RubyError):
    """Raised when a capability operation fails."""
    
    def __init__(
        self,
        message: str,
        capability_id: Optional[str] = None,
        code: str = "CAPABILITY_ERROR",
        details: Optional[Dict[str, Any]] = None,
        status_code: int = 400
    ):
        super().__init__(message, code, details, status_code)
        self.capability_id = capability_id


class CapabilityNotFoundError(NotFoundError):
    """Raised when a capability is not found."""
    
    def __init__(self, capability_id: str):
        super().__init__(
            message=f"Capability not found: {capability_id}",
            resource_type="capability",
            resource_id=capability_id
        )


class DeviceError(RubyError):
    """Raised when a device operation fails."""
    
    def __init__(
        self,
        message: str,
        device_id: Optional[str] = None,
        code: str = "DEVICE_ERROR",
        details: Optional[Dict[str, Any]] = None,
        status_code: int = 400
    ):
        super().__init__(message, code, details, status_code)
        self.device_id = device_id


class DeviceNotFoundError(NotFoundError):
    """Raised when a device is not found."""
    
    def __init__(self, device_id: str):
        super().__init__(
            message=f"Device not found: {device_id}",
            resource_type="device",
            resource_id=device_id
        )


class MemoryError(RubyError):
    """Raised when a memory operation fails."""
    
    def __init__(
        self,
        message: str,
        code: str = "MEMORY_ERROR",
        details: Optional[Dict[str, Any]] = None,
        status_code: int = 400
    ):
        super().__init__(message, code, details, status_code)


class EventError(RubyError):
    """Raised when an event operation fails."""
    
    def __init__(
        self,
        message: str,
        event_id: Optional[str] = None,
        code: str = "EVENT_ERROR",
        details: Optional[Dict[str, Any]] = None,
        status_code: int = 400
    ):
        super().__init__(message, code, details, status_code)
        self.event_id = event_id


class NotificationError(RubyError):
    """Raised when a notification operation fails."""
    
    def __init__(
        self,
        message: str,
        notification_id: Optional[str] = None,
        code: str = "NOTIFICATION_ERROR",
        details: Optional[Dict[str, Any]] = None,
        status_code: int = 400
    ):
        super().__init__(message, code, details, status_code)
        self.notification_id = notification_id


class HermesError(RubyError):
    """Raised when Hermes integration fails."""
    
    def __init__(
        self,
        message: str,
        code: str = "HERMES_ERROR",
        details: Optional[Dict[str, Any]] = None,
        status_code: int = 502
    ):
        super().__init__(message, code, details, status_code)


class ModelError(RubyError):
    """Raised when model integration fails."""
    
    def __init__(
        self,
        message: str,
        code: str = "MODEL_ERROR",
        details: Optional[Dict[str, Any]] = None,
        status_code: int = 502
    ):
        super().__init__(message, code, details, status_code)


class ConfigurationError(RubyError):
    """Raised when configuration is invalid."""
    
    def __init__(
        self,
        message: str,
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            code="CONFIGURATION_ERROR",
            details=details or {},
            status_code=500
        )


class DatabaseError(RubyError):
    """Raised when a database operation fails."""
    
    def __init__(
        self,
        message: str,
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            code="DATABASE_ERROR",
            details=details or {},
            status_code=500
        )


class ExternalServiceError(RubyError):
    """Raised when an external service call fails."""
    
    def __init__(
        self,
        message: str,
        service: str,
        code: str = "EXTERNAL_SERVICE_ERROR",
        details: Optional[Dict[str, Any]] = None,
        status_code: int = 502
    ):
        super().__init__(message, code, details, status_code)
        self.service = service


class ToolError(RubyError):
    """Raised when a tool operation fails."""
    
    def __init__(
        self,
        message: str,
        task_id: Optional[str] = None,
        code: str = "TOOL_ERROR",
        details: Optional[Dict[str, Any]] = None,
        status_code: int = 400
    ):
        super().__init__(message, code, details, status_code)
        self.task_id = task_id


class ToolNotFoundError(NotFoundError):
    """Raised when a tool is not found."""
    
    def __init__(self, tool_id: str):
        super().__init__(
            message=f"Tool not found: {tool_id}",
            resource_type="tool",
            resource_id=tool_id
        )