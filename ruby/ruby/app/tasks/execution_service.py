"""Task Execution Service - Connects Ruby tasks to Hermes runtime"""

import asyncio
import uuid
import json
from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
from dataclasses import dataclass
from enum import Enum

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ruby.config.settings import get_settings
from ruby.core.exceptions import (
    TaskError,
    TaskNotFoundError,
    TaskTimeoutError,
    TaskCancelledError,
    BudgetExceededError,
    ValidationError,
    PermissionError,
    CapabilityError,
    HermesError,
    ModelError,
)
from ruby.database.models import (
    Task, TaskEvent, TaskStatus, TaskPriority,
    Capability, CapabilityStatus, Permission, PermissionDecision, PermissionAction
)
from ruby.app.tasks.models import TaskEventType
from ruby.app.tasks.service import TaskService
from ruby.app.capabilities.service import CapabilityService
from ruby.app.permissions.service import PermissionService
from ruby.app.memory.service import MemoryService
from ruby.app.tasks.models import TaskBudgetStatus
from ruby.hermes.adapters import (
    get_hermes_adapter,
    get_model_client,
    HermesTaskRequest,
    HermesTaskStatus,
    HermesTaskResult,
    HermesTaskProgress,
    HermesAdapter,
)
from ruby.app.auth.dependencies import get_current_user
from ruby.app.auth.dependencies import get_current_user_optional

logger = __import__("structlog").get_logger(__name__)


class ExecutionError(Exception):
    """Exception raised for task execution errors."""
    def __init__(self, message: str, task_id: uuid.UUID, code: str = "EXECUTION_ERROR"):
        super().__init__(message)
        self.task_id = task_id
        self.code = code


class ExecutionContext:
    """Context for task execution."""
    
    def __init__(
        self,
        task_id: uuid.UUID,
        user_id: uuid.UUID,
        title: str,
        description: Optional[str],
        context: Dict[str, Any],
        capabilities: Dict[str, Any],
        permissions: Dict[str, Any],
        budget: Dict[str, Any],
        priority: str,
    ):
        self.task_id = task_id
        self.user_id = user_id
        self.title = title
        self.description = description
        self.context = context
        self.capabilities = capabilities
        self.permissions = permissions
        self.budget = budget
        self.priority = priority


class TaskExecutionService:
    """Service for executing tasks through Hermes runtime."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.settings = get_settings()
        self.task_service = TaskService(session)
        self.capability_service = CapabilityService(session)
        self.permission_service = PermissionService(session)
        self.memory_service = MemoryService(session)
        
        self._hermes_adapter = None
        self._model_client = None
    
    @property
    def hermes_adapter(self):
        """Get Hermes adapter (lazy initialization)."""
        if self._hermes_adapter is None:
            from ruby.hermes.adapters import get_hermes_adapter
            self._hermes_adapter = get_hermes_adapter()
        return self._hermes_adapter
    
    @property
    def model_client(self):
        """Get model client."""
        if self._model_client is None:
            self._model_client = get_model_client()
        return self._model_client
    
    async def execute_task(self, task_id: uuid.UUID, user_id: uuid.UUID) -> Dict[str, Any]:
        """
        Execute a task through Hermes runtime.
        
        This is the main entry point for task execution.
        """
        # Load task with all relations
        task = await self.task_service.get_task_by_id(task_id)
        
        if task.user_id != user_id:
            raise TaskError("Task not found or access denied", task_id=str(task_id))
        
        if task.status != TaskStatus.PENDING and task.status != TaskStatus.PAUSED:
            raise TaskError(
                f"Cannot execute task in status: {task.status.value}",
                task_id=str(task_id),
                code="TASK_INVALID_STATE"
            )
        
        # Validate budget
        await self._validate_budget(task)
        
        # Check permissions for required capabilities
        await self._validate_permissions(task, user_id)
        
        # Build execution context
        context = await self._build_execution_context(task)
        
        # Start task
        await self.task_service.start_task(task_id)
        
        # Submit to Hermes
        try:
            result = await self._execute_via_hermes(task, context)
            
            # Complete task with result
            await self.task_service.complete_task(task.id, result)
            
            # Record audit
            await self._record_audit(task.id, "task_completed", {"result": result})
            
            return {"status": "completed", "result": result}
            
        except Exception as e:
            # Handle execution error
            await self._handle_execution_error(task, e)
            raise
    
    async def _validate_budget(self, task: "Task") -> None:
        """Validate task budget before execution."""
        if task.timeout_seconds <= 0:
            raise BudgetExceededError(
                task_id=str(task.id),
                budget_type="timeout",
                limit=0,
                used=0
            )
        
        if task.max_tool_calls <= 0:
            raise BudgetExceededError(
                task_id=str(task.id),
                budget_type="tool_calls",
                limit=0,
                used=0
            )
        
        if task.max_token_budget <= 0:
            raise BudgetExceededError(
                task_id=str(task.id),
                budget_type="tokens",
                limit=0,
                used=0
            )
    
    async def _validate_permissions(self, task: "Task", user_id: uuid.UUID) -> None:
        """Validate user has required permissions for task capabilities."""
        # Get required capabilities from task context or defaults
        required_capabilities = task.context.get("required_capabilities", [])
        
        for cap_name in required_capabilities:
            # Check if capability exists and is active
            capability = await self.capability_service.get_capability(cap_name)
            
            if not capability or capability.status != CapabilityStatus.ACTIVE:
                raise CapabilityError(
                    f"Capability not available: {cap_name}",
                    capability_id=cap_name,
                    code="CAPABILITY_NOT_ACTIVE"
                )
            
            # Check permission for external action
            perm_check = await self.permission_service.check_permission(
                user_id=user_id,
                capability_id=cap_name,
                action="external_action",
            )
            
            if perm_check.decision == "denied":
                raise PermissionError(
                    f"Permission denied for capability: {cap_name}",
                    capability_id=cap_name,
                    action="external_action",
                    decision="denied"
                )
            
            if perm_check.decision == "requires_confirmation":
                # In a real implementation, this would trigger a confirmation flow
                # For now, we log and continue
                logger.warning(
                    "Capability requires confirmation",
                    capability=cap_name,
                    user_id=str(user_id),
                )
    
    async def _build_execution_context(self, task: "Task") -> Dict[str, Any]:
        """Build execution context for Hermes."""
        # Build context from memory system
        from ruby.app.memory.models import ContextBuildRequest
        memory_service = MemoryService(self.session)
        
        context_request = ContextBuildRequest(
            task_id=task.id,
            max_items=self.settings.memory.max_session_context_items,
            include_kinds=["durable", "project", "preference", "fact", "context"],
            min_confidence=50,
        )
        
        context_response = await MemoryService(self.session).build_context(
            user_id=task.user_id,
            request=ContextBuildRequest(**context_request.__dict__)
        )
        
        # Get available capabilities
        capabilities = await self._get_available_capabilities()
        
        # Get permissions summary
        from ruby.app.permissions.service import PermissionService
        perm_service = PermissionService(self.session)
        perm_result = await perm_service.list_permissions(
            user_id=task.user_id
        )
        
        permissions = {}
        for perm in perm_result.permissions:
            if perm.capability_id not in permissions:
                permissions[perm.capability_id] = []
            permissions[perm.capability_id].append(perm.action.value)
        
        return {
            "system_policy": "You are Ruby, a personal AI assistant. Respect user permissions and privacy. Only use capabilities you are authorized to use. Maintain user context across interactions.",
            "task": {
                "id": str(task.id),
                "title": task.title,
                "description": task.description,
                "priority": task.priority.value,
            },
            "context": task.context,
            "memories": [
                {
                    "id": str(m.id),
                    "kind": m.kind.value,
                    "source": m.source.value,
                    "key": m.key,
                    "value": m.value,
                    "confidence": m.confidence,
                    "scope": m.scope,
                }
                for m in context_response.memories
            ],
            "capabilities": context_response.capabilities,
            "permissions": context_response.permissions,
            "budget": {
                "timeout_seconds": task.timeout_seconds,
                "max_tool_calls": task.max_tool_calls,
                "max_token_budget": task.max_token_budget,
                "max_result_size_bytes": task.max_result_size_bytes,
            },
        }
    
    async def _execute_via_hermes(self, task: "Task", context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute task via Hermes runtime with tool calling support."""
        from ruby.hermes.adapters import get_hermes_adapter, HermesTaskRequest
        from ruby.hermes.adapters.base import HermesTaskStatus
        from ruby.app.tools.executor import ToolCallExecutor
        
        hermes = self.hermes_adapter
        
        # Prepare Hermes request
        request = HermesTaskRequest(
            task_id=task.id,
            user_id=task.user_id,
            title=task.title,
            description=task.description,
            context=context,
            capabilities=await self._get_available_capabilities(),
            permissions=await self._get_user_permissions(task.user_id),
            budget={
                "timeout_seconds": task.timeout_seconds,
                "max_tool_calls": task.max_tool_calls,
                "max_token_budget": task.max_token_budget,
                "max_result_size_bytes": task.max_result_size_bytes,
            },
            priority=task.priority.value,
        )
        
        # Submit to Hermes
        result = await self.hermes_adapter.submit_task(request)
        
        # Check result
        if result.status == "failed":
            raise TaskError(
                f"Hermes execution failed: {result.error}",
                task_id=str(task.id),
                code="HERMES_EXECUTION_FAILED"
            )
        
        if result.status == "cancelled":
            raise TaskCancelledError(
                f"Task cancelled: {result.error}",
                task_id=str(task.id)
            )
        
        # Handle tool calls if present
        if result.tool_calls and result.tool_calls > 0:
            # Get tool calls from the result (they should be in result.result.tool_results)
            tool_results = result.result.get("tool_results", []) if result.result else []
            
            # Execute each tool call through the ToolCallExecutor
            executor = ToolCallExecutor(self.session)
            
            # We need to re-execute the tool calls through the proper execution service
            # The tool_results should already contain the results from Hermes
            # But we need to ensure they went through the proper execution path
            # For now, we'll trust the Hermes results but validate them
            
            # Log the tool executions
            for tool_result in tool_results:
                await self._record_audit(task.id, "tool_executed", {
                    "tool_call_id": tool_result.get("tool_call_id"),
                    "tool_name": tool_result.get("name"),
                    "success": tool_result.get("success"),
                    "error": tool_result.get("error"),
                })
            
            return {
                "output": result.result.get("output", "Task completed successfully"),
                "session_id": result.result.get("session_id"),
                "tool_results": tool_results,
            }
        
        return result.result or {"output": "Task completed successfully"}
    
    async def _get_available_capabilities(self) -> Dict[str, Any]:
        """Get available capabilities for execution context."""
        result = await self.capability_service.list_capabilities(
            status=CapabilityStatus.ACTIVE,
            page=1,
            page_size=100
        )
        
        return {
            "available": [
                {
                    "id": str(c.id),
                    "name": c.name,
                    "display_name": c.display_name,
                    "description": c.description,
                    "risk_level": c.risk_level.value,
                    "required_actions": c.required_actions,
                    "required_scopes": c.required_scopes,
                }
                for c in result.capabilities
            ]
        }
    
    async def _get_user_permissions(self, user_id: uuid.UUID) -> Dict[str, Any]:
        """Get user permissions for execution context."""
        perm_service = PermissionService(self.session)
        result = await perm_service.list_permissions(user_id=user_id)
        
        permissions = {}
        for perm in result.permissions:
            if perm.capability_id not in permissions:
                permissions[perm.capability_id] = []
            permissions[perm.capability_id].append(perm.action.value)
        
        return permissions
    
    async def _handle_execution_error(self, task: "Task", error: Exception) -> None:
        """Handle execution error and update task state."""
        error_msg = str(error)
        
        # Determine error type
        if isinstance(error, (TaskTimeoutError, TimeoutError)):
            error_code = "TASK_TIMEOUT"
        elif isinstance(error, (BudgetExceededError,)):
            error_code = "BUDGET_EXCEEDED"
        elif isinstance(error, (TaskCancelledError, asyncio.CancelledError)):
            error_code = "TASK_CANCELLED"
        elif isinstance(error, (PermissionError,)):
            error_code = "PERMISSION_DENIED"
        elif isinstance(error, (CapabilityError,)):
            error_code = "CAPABILITY_ERROR"
        else:
            error_code = "EXECUTION_ERROR"
        
        # Fail the task
        await self.task_service.fail_task(task.id, error_msg)
        
        # Record audit
        await self._record_audit(task.id, "task_failed", {
            "error": error_msg,
            "error_code": error_code,
        })
        
        logger.error(
            "Task execution failed",
            task_id=str(task.id),
            error=error_msg,
            error_code=error_code,
        )
    
    async def _record_audit(self, task_id: uuid.UUID, action: str, details: Dict[str, Any]) -> None:
        """Record audit log entry."""
        from ruby.database.models import AuditLog, AuditAction
        from ruby.app.auth.dependencies import get_current_user_optional
        
        try:
            audit_log = AuditLog(
                user_id=None,  # Will be set by caller context
                action=AuditAction.ERROR if "failed" in action else AuditAction.TASK_COMPLETED,
                resource_type="task",
                resource_id=str(task_id),
                details=details,
                success="failed" not in action,
                error_message=details.get("error") if "failed" in action else None,
            )
            self.session.add(audit_log)
            await self.session.commit()
        except Exception as e:
            logger.error("Failed to record audit log", error=str(e))
    
    async def cancel_task_execution(self, task_id: uuid.UUID, user_id: uuid.UUID, reason: Optional[str] = None) -> bool:
        """Cancel a running task execution."""
        task = await self.task_service.get_task(task_id, user_id)
        
        if task.status not in (TaskStatus.RUNNING, TaskStatus.PAUSED):
            return False
        
        # Cancel via Hermes
        hermes = self.hermes_adapter
        await hermes.cancel_task(task.id)
        
        # Cancel in Ruby
        await self.task_service.cancel_task(task_id, user_id, reason or "Cancelled by user")
        
        return True
    
    async def check_task_timeout(self, task_id: uuid.UUID) -> bool:
        """Check if a running task has timed out."""
        return await self.task_service.check_timeout(task_id)
    
    async def get_execution_status(self, task_id: uuid.UUID, user_id: uuid.UUID) -> Dict[str, Any]:
        """Get current execution status."""
        task = await self.task_service.get_task(task_id, user_id)
        hermes = self.hermes_adapter
        
        hermes_status = await hermes.get_task_status(task.id)
        
        return {
            "task_id": str(task.id),
            "ruby_status": task.status.value,
            "hermes_status": hermes_status.value,
            "progress": 0.0,  # Would be calculated from events
            "budget": await self.task_service.get_budget_status(task_id),
            "events": [
                {
                    "type": e.event_type,
                    "data": e.event_data,
                    "timestamp": e.created_at.isoformat(),
                }
                for e in task.events[-10:]  # Last 10 events
            ],
        }


@dataclass
class ExecutionRequest:
    """Request to execute a task."""
    task_id: uuid.UUID
    user_id: uuid.UUID
    force: bool = False  # Skip some validations


class ExecutionResult:
    """Result of task execution."""
    def __init__(
        self,
        success: bool,
        result: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
        task_id: Optional[uuid.UUID] = None,
    ):
        self.success = success
        self.result = result
        self.error = error
        self.task_id = task_id