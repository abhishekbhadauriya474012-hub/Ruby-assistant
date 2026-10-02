"""Ruby Tool Call Executor - Execute parsed tool calls through ToolExecutionService"""

import uuid
from typing import Any, Dict, List, Optional
from datetime import datetime, timezone

from ruby.app.tools.service import ToolExecutionService
from ruby.app.tools.models import ToolExecutionRequest, ToolExecutionResponse
from ruby.app.tools.service import ToolNotFoundError, SchemaValidationError
from ruby.database.models import Task, Tool, ToolInvocation, ToolInvocationStatus, ToolStatus, CapabilityStatus
from ruby.core.exceptions import ToolError, CapabilityError, PermissionError, BudgetExceededError
from ruby.app.tools.models import ToolExecutionResponse
from ruby.database.models import ToolInvocationStatus as ToolInvocationStatusEnum


class ToolCallExecutorError(Exception):
    """Exception raised when tool call execution fails."""
    def __init__(self, message: str, error_code: str = "EXECUTION_ERROR", task_id: Optional[str] = None):
        super().__init__(message)
        self.error_code = error_code
        self.task_id = task_id


class ToolCallExecutionResult:
    """Result of executing a tool call."""
    def __init__(
        self,
        success: bool,
        tool_call_id: str,
        tool_name: str,
        result: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
        error_code: Optional[str] = None,
        invocation_id: Optional[str] = None,
        duration_ms: Optional[int] = None
    ):
        self.success = success
        self.tool_call_id = tool_call_id
        self.tool_name = tool_name
        self.result = result
        self.error = error
        self.error_code = error_code
        self.invocation_id = invocation_id
        self.duration_ms = duration_ms


class ToolCallExecutor:
    """Executes parsed tool calls through the existing ToolExecutionService."""
    
    def __init__(self, session):
        self.session = session
        self.execution_service = None  # Lazy initialized
    
    def _get_execution_service(self):
        """Lazy initialization of ToolExecutionService."""
        if self.execution_service is None:
            from ruby.app.tools.service import ToolExecutionService
            self.execution_service = ToolExecutionService(self.session)
        return self.execution_service
    
    async def execute_tool_call(
        self,
        task_id: uuid.UUID,
        user_id: uuid.UUID,
        tool_call_id: str,
        tool_name: str,
        arguments: Dict[str, Any],
        idempotency_key: Optional[str] = None,
        confirmation_provided: bool = False
    ) -> Dict[str, Any]:
        """
        Execute a single tool call through the ToolExecutionService.
        
        Returns a standardized result dict compatible with the model response format.
        """
        # Resolve tool by name
        from ruby.app.tools.service import ToolService, ToolNotFoundError
        from ruby.database.models import Tool, ToolStatus
        
        # Get tool by name
        tool_service = ToolService(self.session)
        try:
            tool = await tool_service.get_tool_by_name(tool_name)
        except Exception:
            # Tool not found
            return {
                "success": False,
                "tool_call_id": tool_call_id,
                "tool_name": tool_name,
                "error": f"Tool not found: {tool_name}",
                "error_code": "TOOL_NOT_FOUND",
                "invocation_id": "",
                "duration_ms": 0
            }
        
        # Check if tool is enabled and active
        if not tool.enabled:
            return {
                "success": False,
                "tool_call_id": tool_call_id,
                "tool_name": tool_name,
                "error": f"Tool is disabled: {tool_name}",
                "error_code": "TOOL_DISABLED",
                "invocation_id": "",
                "duration_ms": 0
            }
        
        if tool.status != ToolStatus.ACTIVE:
            return {
                "success": False,
                "tool_call_id": tool_call_id,
                "tool_name": tool_name,
                "error": f"Tool is not active: {tool.status.value}",
                "error_code": "TOOL_NOT_ACTIVE",
                "invocation_id": "",
                "duration_ms": 0
            }
        
        # Execute through ToolExecutionService
        execution_service = self._get_execution_service()
        
        try:
            execution_request = ToolExecutionRequest(
                tool_id=tool.id,
                input_args=arguments,
                idempotency_key=idempotency_key,
                confirmation_provided=confirmation_provided
            )
            
            result = await execution_service.execute_tool(
                task_id=task_id,
                user_id=user_id,
                request=execution_request
            )
            
            return {
                "success": result.success,
                "tool_call_id": tool_call_id,
                "tool_name": tool_name,
                "result": result.result,
                "error": result.error,
                "error_code": result.error_code,
                "invocation_id": result.invocation_id,
                "duration_ms": result.duration_ms
            }
            
        except Exception as e:
            return {
                "success": False,
                "tool_call_id": tool_call_id,
                "tool_name": tool_name,
                "error": str(e),
                "error_code": getattr(e, 'code', 'EXECUTION_ERROR'),
                "invocation_id": "",
                "duration_ms": 0
            }
    
    async def execute_multiple_tool_calls(
        self,
        task_id: uuid.UUID,
        user_id: uuid.UUID,
        tool_calls: List[Dict[str, Any]],
        confirmation_provided: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Execute multiple tool calls sequentially.
        
        Args:
            task_id: The task ID
            user_id: The user ID
            tool_calls: List of dicts with keys: id, name, arguments
            confirmation_provided: Whether user provided confirmation for confirmation-required tools
            
        Returns:
            List of execution result dicts
        """
        results = []
        
        for tc in tool_calls:
            tool_call_id = tc.get("id", "")
            tool_name = tc.get("name", "")
            arguments = tc.get("arguments", {})
            
            if not tool_call_id or not tool_name:
                results.append({
                    "success": False,
                    "tool_call_id": tool_call_id,
                    "tool_name": tool_name,
                    "error": "Missing tool_call_id or tool_name",
                    "error_code": "INVALID_TOOL_CALL",
                    "invocation_id": "",
                    "duration_ms": 0
                })
                continue
            
            # Generate idempotency key if not provided
            idempotency_key = f"{task_id}:{tool_call_id}"
            
            result = await self.execute_tool_call(
                task_id=task_id,
                user_id=user_id,
                tool_call_id=tool_call_id,
                tool_name=tool_name,
                arguments=arguments,
                idempotency_key=idempotency_key,
                confirmation_provided=False  # TODO: Handle confirmation flow
            )
            results.append(result)
        
        return results