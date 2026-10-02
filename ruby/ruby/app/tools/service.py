"""Ruby Tools - Service Layer"""

import uuid
import importlib
import time
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List, Tuple
from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ruby.config.settings import get_settings
from ruby.core.exceptions import (
    ToolError,
    ToolNotFoundError,
    ValidationError,
    PermissionError,
    CapabilityError,
    ConflictError,
)
from ruby.database.models import (
    Tool, ToolInvocation, ToolStatus, ToolRiskLevel, ToolInvocationStatus,
    Capability, CapabilityStatus, Permission, PermissionAction, PermissionScope, PermissionDecision,
    Task, TaskStatus, User,
)
from ruby.app.tools.models import (
    ToolCreate,
    ToolUpdate,
    ToolResponse,
    ToolListResponse,
    ToolInvocationCreate,
    ToolInvocationResponse,
    ToolExecutionRequest,
    ToolExecutionResponse,
)
from ruby.app.capabilities.service import CapabilityService
from ruby.app.permissions.service import PermissionService
from ruby.app.tasks.service import TaskService


class SchemaValidationError(Exception):
    """Exception raised when schema validation fails."""
    def __init__(self, message: str, field_errors: List[Dict[str, Any]]):
        super().__init__(message)
        self.field_errors = field_errors


class ToolService:
    """Service for managing tool registry."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.settings = get_settings()
        self.capability_service = CapabilityService(session)

    async def register_tool(self, tool_data: ToolCreate) -> Tool:
        """Register a new tool."""
        # Check if tool already exists
        existing = await self.session.execute(
            select(Tool).where(Tool.name == tool_data.name)
        )
        if existing.scalar_one_or_none():
            raise ConflictError(f"Tool already exists: {tool_data.name}")

        # Verify capability exists and is active
        capability = await self.capability_service.get_capability_by_id(tool_data.capability_id)
        if capability.status != CapabilityStatus.ACTIVE:
            raise CapabilityError(
                f"Capability is not active: {capability.status.value}",
                capability_id=str(tool_data.capability_id),
                code="CAPABILITY_NOT_ACTIVE"
            )

        # Validate implementation path can be imported
        self._validate_implementation(tool_data.implementation)

        # Validate schemas
        self._validate_schema(tool_data.input_schema, "input_schema")
        if tool_data.output_schema:
            self._validate_schema(tool_data.output_schema, "output_schema")

        tool = Tool(
            name=tool_data.name,
            display_name=tool_data.display_name,
            version=tool_data.version,
            description=tool_data.description,
            capability_id=tool_data.capability_id,
            status=tool_data.status,
            enabled=tool_data.enabled,
            input_schema=tool_data.input_schema,
            output_schema=tool_data.output_schema,
            risk_level=tool_data.risk_level,
            required_permissions=tool_data.required_permissions,
            requires_confirmation=tool_data.requires_confirmation,
            confirmation_message=tool_data.confirmation_message,
            timeout_seconds=tool_data.timeout_seconds,
            max_retries=tool_data.max_retries,
            retryable_errors=tool_data.retryable_errors,
            idempotent=tool_data.idempotent,
            idempotency_key_template=tool_data.idempotency_key_template,
            implementation=tool_data.implementation,
            implementation_config=tool_data.implementation_config,
            tags=tool_data.tags,
            documentation_url=tool_data.documentation_url,
        )

        self.session.add(tool)
        await self.session.commit()
        await self.session.refresh(tool)

        return tool

    async def get_tool(self, tool_id: uuid.UUID) -> Tool:
        """Get a tool by UUID."""
        result = await self.session.execute(
            select(Tool).where(Tool.id == tool_id)
        )
        tool = result.scalar_one_or_none()

        if not tool:
            raise ToolNotFoundError(str(tool_id))

        return tool

    async def get_tool_by_name(self, name: str) -> Tool:
        """Get a tool by name."""
        result = await self.session.execute(
            select(Tool).where(Tool.name == name)
        )
        tool = result.scalar_one_or_none()

        if not tool:
            raise ToolNotFoundError(name)

        return tool

    async def update_tool(
        self,
        tool_id: uuid.UUID,
        tool_data: ToolUpdate
    ) -> Tool:
        """Update a tool."""
        tool = await self.get_tool(tool_id)

        if tool_data.display_name is not None:
            tool.display_name = tool_data.display_name
        if tool_data.version is not None:
            tool.version = tool_data.version
        if tool_data.description is not None:
            tool.description = tool_data.description
        if tool_data.status is not None:
            tool.status = tool_data.status
        if tool_data.enabled is not None:
            tool.enabled = tool_data.enabled
        if tool_data.input_schema is not None:
            self._validate_schema(tool_data.input_schema, "input_schema")
            tool.input_schema = tool_data.input_schema
        if tool_data.output_schema is not None:
            self._validate_schema(tool_data.output_schema, "output_schema")
            tool.output_schema = tool_data.output_schema
        if tool_data.risk_level is not None:
            tool.risk_level = tool_data.risk_level
        if tool_data.required_permissions is not None:
            tool.required_permissions = tool_data.required_permissions
        if tool_data.requires_confirmation is not None:
            tool.requires_confirmation = tool_data.requires_confirmation
        if tool_data.confirmation_message is not None:
            tool.confirmation_message = tool_data.confirmation_message
        if tool_data.timeout_seconds is not None:
            tool.timeout_seconds = tool_data.timeout_seconds
        if tool_data.max_retries is not None:
            tool.max_retries = tool_data.max_retries
        if tool_data.retryable_errors is not None:
            tool.retryable_errors = tool_data.retryable_errors
        if tool_data.idempotent is not None:
            tool.idempotent = tool_data.idempotent
        if tool_data.idempotency_key_template is not None:
            tool.idempotency_key_template = tool_data.idempotency_key_template
        if tool_data.implementation is not None:
            self._validate_implementation(tool_data.implementation)
            tool.implementation = tool_data.implementation
        if tool_data.implementation_config is not None:
            tool.implementation_config = tool_data.implementation_config
        if tool_data.tags is not None:
            tool.tags = tool_data.tags
        if tool_data.documentation_url is not None:
            tool.documentation_url = tool_data.documentation_url

        tool.updated_at = datetime.now(timezone.utc)

        await self.session.commit()
        await self.session.refresh(tool)

        return tool

    async def list_tools(
        self,
        capability_id: Optional[uuid.UUID] = None,
        status: Optional[ToolStatus] = None,
        enabled: Optional[bool] = None,
        risk_level: Optional[ToolRiskLevel] = None,
        tags: Optional[List[str]] = None,
        page: int = 1,
        page_size: int = 50
    ) -> ToolListResponse:
        """List tools with filtering."""
        query = select(Tool)

        if capability_id:
            query = query.where(Tool.capability_id == capability_id)
        if status:
            query = query.where(Tool.status == status)
        if enabled is not None:
            query = query.where(Tool.enabled == enabled)
        if risk_level:
            query = query.where(Tool.risk_level == risk_level)
        if tags:
            for tag in tags:
                query = query.where(Tool.tags.contains([tag]))

        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar()

        # Apply pagination
        query = query.order_by(Tool.name)
        query = query.offset((page - 1) * page_size).limit(page_size)

        result = await self.session.execute(query)
        tools = result.scalars().all()

        return ToolListResponse(
            tools=[ToolResponse.model_validate(t) for t in tools],
            total=total
        )

    async def delete_tool(self, tool_id: uuid.UUID) -> bool:
        """Delete a tool (admin only)."""
        tool = await self.get_tool(tool_id)

        await self.session.delete(tool)
        await self.session.commit()

        return True

    def _validate_implementation(self, implementation: str) -> None:
        """Validate that the implementation path is importable."""
        try:
            module_path, function_name = implementation.rsplit(":", 1)
            importlib.import_module(module_path)
        except (ImportError, ValueError, AttributeError) as e:
            raise ValidationError(
                f"Invalid implementation path: {implementation}. Error: {str(e)}",
                field_errors=[{"field": "implementation", "message": str(e)}]
            )

    def _validate_schema(self, schema: Dict[str, Any], field_name: str) -> None:
        """Validate JSON Schema structure."""
        if not isinstance(schema, dict):
            raise ValidationError(
                f"{field_name} must be a valid JSON Schema object",
                field_errors=[{"field": field_name, "message": "Must be an object"}]
            )

        if "type" not in schema:
            raise ValidationError(
                f"{field_name} must have a 'type' field",
                field_errors=[{"field": field_name, "message": "Missing 'type'"}]
            )


class ToolExecutionService:
    """Centralized tool execution with validation, permissions, budget, and audit."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.settings = get_settings()
        self.tool_service = ToolService(session)
        self.capability_service = CapabilityService(session)
        self.permission_service = PermissionService(session)
        self.task_service = TaskService(session)

    async def execute_tool(
        self,
        task_id: uuid.UUID,
        user_id: uuid.UUID,
        request: ToolExecutionRequest
    ) -> ToolExecutionResponse:
        """
        Execute a tool through the controlled execution path.
        
        Flow:
        1. Validate task exists and is in valid state
        2. Look up tool and capability
        3. Validate tool is enabled and capability is active
        4. Validate input schema
        5. Check permissions
        6. Check budget
        7. Check confirmation if required
        8. Check idempotency
        9. Execute tool
        10. Validate output schema
        11. Record audit/event
        12. Return structured result
        """
        # 1. Validate task
        task = await self.task_service.get_task_by_id(task_id)
        if task.user_id != user_id:
            raise ToolError("Task not found or access denied", task_id=str(task_id))

        if task.status not in (TaskStatus.RUNNING, TaskStatus.PAUSED):
            raise ToolError(
                f"Cannot execute tool on task in status: {task.status.value}",
                task_id=str(task_id),
                code="TASK_INVALID_STATE"
            )

        # 2. Look up tool and capability
        tool = await self.tool_service.get_tool(request.tool_id)
        capability = await self.capability_service.get_capability_by_id(tool.capability_id)

        # 3. Validate tool and capability state
        if not tool.enabled:
            raise ToolError(
                f"Tool is disabled: {tool.name}",
                task_id=str(task_id),
                code="TOOL_DISABLED"
            )
        if tool.status != ToolStatus.ACTIVE:
            raise ToolError(
                f"Tool is not active: {tool.status.value}",
                task_id=str(task_id),
                code="TOOL_NOT_ACTIVE"
            )
        if capability.status != CapabilityStatus.ACTIVE:
            raise CapabilityError(
                f"Capability is not active: {capability.status.value}",
                capability_id=str(capability.id),
                code="CAPABILITY_NOT_ACTIVE"
            )

        # 4. Validate input schema
        try:
            validated_input = self._validate_input(tool.input_schema, request.input_args)
        except SchemaValidationError as e:
            await self._record_invocation_failure(
                task_id, user_id, tool.id, capability.id,
                request.input_args, request.idempotency_key,
                "validation_error", str(e),
                task.current_turn + 1,
                e.field_errors
            )
            return ToolExecutionResponse(
                success=False,
                error=str(e),
                invocation_id="",
                status=ToolInvocationStatus.FAILED,
                error_code="VALIDATION_ERROR"
            )

        # 5. Check permissions
        perm_decision = await self._check_tool_permissions(
            user_id, tool, capability, request.confirmation_provided
        )

        if perm_decision.decision == PermissionDecision.DENIED:
            await self._record_invocation_failure(
                task_id, user_id, tool.id, capability.id,
                validated_input, request.idempotency_key,
                "permission_denied", perm_decision.reason,
                task.current_turn + 1
            )
            return ToolExecutionResponse(
                success=False,
                error=perm_decision.reason,
                invocation_id="",
                status=ToolInvocationStatus.FAILED,
                error_code="PERMISSION_DENIED"
            )

        if perm_decision.decision == PermissionDecision.REQUIRES_CONFIRMATION:
            if not request.confirmation_provided:
                await self._record_invocation_failure(
                    task_id, user_id, tool.id, capability.id,
                    validated_input, request.idempotency_key,
                    "confirmation_required", perm_decision.reason,
                    task.current_turn + 1
                )
                return ToolExecutionResponse(
                    success=False,
                    error=perm_decision.reason,
                    invocation_id="",
                    status=ToolInvocationStatus.FAILED,
                    error_code="CONFIRMATION_REQUIRED"
                )

        # 6. Check budget (tool calls)
        if task.tool_calls_count >= task.max_tool_calls:
            await self._record_invocation_failure(
                task_id, user_id, tool.id, capability.id,
                validated_input, request.idempotency_key,
                "budget_exceeded", "Tool call budget exceeded",
                task.current_turn + 1
            )
            return ToolExecutionResponse(
                success=False,
                error="Tool call budget exceeded",
                invocation_id="",
                status=ToolInvocationStatus.FAILED,
                error_code="BUDGET_EXCEEDED"
            )

        # 7. Check idempotency
        idempotency_key = request.idempotency_key
        if tool.idempotent and idempotency_key:
            existing = await self._check_idempotency(idempotency_key)
            if existing:
                return ToolExecutionResponse(
                    success=True,
                    result=existing.output_result,
                    invocation_id=existing.invocation_id,
                    status=ToolInvocationStatus.COMPLETED
                )

        # 8. Create invocation record
        invocation = await self._create_invocation(
            task_id, user_id, tool.id, capability.id,
            validated_input, idempotency_key,
            perm_decision.decision, perm_decision.reason,
            perm_decision.decision == PermissionDecision.REQUIRES_CONFIRMATION,
            request.confirmation_provided,
            task.current_turn + 1
        )

        invocation_id = invocation.invocation_id

        try:
            # 9. Execute tool
            result = await self._execute_tool_implementation(
                tool, validated_input, invocation, task
            )

            # 10. Validate output schema
            if tool.output_schema:
                self._validate_output(tool.output_schema, result)

            # 11. Update invocation with success
            await self._update_invocation_success(invocation, result)

            # 12. Update task budget
            await self.task_service.record_tool_call(
                task_id=task_id,
                tool_name=tool.name,
                arguments=validated_input,
                result=result,
                tokens_used=invocation.tokens_used
            )

            # 13. Return success
            return ToolExecutionResponse(
                success=True,
                result=result,
                invocation_id=invocation_id,
                status=ToolInvocationStatus.COMPLETED,
                duration_ms=invocation.duration_ms
            )

        except Exception as e:
            # Handle execution error
            await self._handle_execution_error(invocation, tool, e)
            
            # Check if retryable
            if self._is_retryable(tool, e) and invocation.retry_count < tool.max_retries:
                # Would implement retry logic here
                pass

            return ToolExecutionResponse(
                success=False,
                error=str(e),
                invocation_id=invocation_id,
                status=ToolInvocationStatus.FAILED,
                error_code=getattr(e, 'code', 'EXECUTION_ERROR'),
                duration_ms=invocation.duration_ms
            )

    def _validate_input(self, schema: Dict[str, Any], input_args: Dict[str, Any]) -> Dict[str, Any]:
        """Validate input arguments against JSON schema."""
        # For Phase 3, we use a simple validation approach
        # In production, consider using jsonschema library
        required_fields = schema.get("required", [])
        properties = schema.get("properties", {})

        # Check required fields
        for field in required_fields:
            if field not in input_args:
                raise SchemaValidationError(
                    f"Missing required field: {field}",
                    [{"field": field, "message": "Required field is missing"}]
                )

        # Check for unexpected fields
        for field in input_args:
            if field not in properties:
                raise SchemaValidationError(
                    f"Unexpected field: {field}",
                    [{"field": field, "message": "Field not defined in schema"}]
                )

        # Type validation (basic)
        for field, value in input_args.items():
            if field in properties:
                expected_type = properties[field].get("type")
                if expected_type and not self._check_type(value, expected_type):
                    raise SchemaValidationError(
                        f"Field '{field}' has wrong type. Expected {expected_type}",
                        [{"field": field, "message": f"Expected {expected_type}"}]
                    )

        return input_args

    def _validate_output(self, schema: Dict[str, Any], output: Dict[str, Any]) -> None:
        """Validate output against JSON schema (basic)."""
        # Similar to input validation but more lenient
        required_fields = schema.get("required", [])
        properties = schema.get("properties", {})

        for field in required_fields:
            if field not in output:
                raise SchemaValidationError(
                    f"Missing required output field: {field}",
                    [{"field": field, "message": "Required output field is missing"}]
                )

    def _check_type(self, value: Any, expected_type: str) -> bool:
        """Check if value matches expected JSON schema type."""
        type_map = {
            "string": str,
            "number": (int, float),
            "integer": int,
            "boolean": bool,
            "array": list,
            "object": dict,
        }
        expected = type_map.get(expected_type)
        if expected is None:
            return True  # Unknown type, skip validation
        return isinstance(value, expected)

    async def _check_tool_permissions(
        self,
        user_id: uuid.UUID,
        tool: Tool,
        capability: Capability,
        confirmation_provided: bool
    ) -> PermissionCheckResponse:
        """Check permissions for tool execution."""
        # Determine required action based on tool risk level and config
        required_action = "external_action"  # Default for tools
        
        if tool.required_permissions:
            # Use first required permission as primary
            for perm in tool.required_permissions:
                if perm.get("action") in [a.value for a in PermissionAction]:
                    required_action = perm["action"]
                    break

        # Use permission service to check
        from ruby.app.permissions.models import PermissionCheckRequest
        request = PermissionCheckRequest(
            capability_id=capability.name,
            action=PermissionAction(required_action),
            scope=PermissionScope.USER,
        )

        return await self.permission_service.check_permission(user_id, request)

    async def _create_invocation(
        self,
        task_id: uuid.UUID,
        user_id: uuid.UUID,
        tool_id: uuid.UUID,
        capability_id: uuid.UUID,
        input_args: Dict[str, Any],
        idempotency_key: Optional[str],
        permission_decision: str,
        permission_reason: Optional[str],
        confirmation_required: bool,
        confirmation_provided: bool,
        turn_number: int = 1
    ) -> ToolInvocation:
        """Create tool invocation record."""
        invocation = ToolInvocation(
            task_id=task_id,
            user_id=user_id,
            tool_id=tool_id,
            capability_id=capability_id,
            invocation_id=f"inv_{uuid.uuid4().hex[:16]}",
            idempotency_key=idempotency_key,
            input_args=input_args,
            permission_decision=permission_decision,
            permission_reason=permission_reason,
            confirmation_required=confirmation_required,
            confirmation_provided=confirmation_provided,
            status=ToolInvocationStatus.RUNNING,
            started_at=datetime.now(timezone.utc),
            turn_number=turn_number,
        )

        self.session.add(invocation)
        await self.session.commit()
        await self.session.refresh(invocation)

        return invocation

    async def _execute_tool_implementation(
        self,
        tool: Tool,
        input_args: Dict[str, Any],
        invocation: ToolInvocation,
        task: Task
    ) -> Dict[str, Any]:
        """Execute the actual tool implementation."""
        # Import the tool function
        module_path, function_name = tool.implementation.rsplit(":", 1)
        module = importlib.import_module(module_path)
        tool_func = getattr(module, function_name)

        # Prepare context for tool
        context = {
            "task_id": str(task.id),
            "user_id": str(task.user_id),
            "invocation_id": invocation.invocation_id,
            "tool_config": tool.implementation_config or {},
        }

        # Execute with timeout
        import asyncio
        try:
            # Check if function is async
            if asyncio.iscoroutinefunction(tool_func):
                result = await asyncio.wait_for(
                    tool_func(input_args, context),
                    timeout=tool.timeout_seconds
                )
            else:
                # Run sync function in thread pool
                result = await asyncio.wait_for(
                    asyncio.to_thread(tool_func, input_args, context),
                    timeout=tool.timeout_seconds
                )
        except asyncio.TimeoutError:
            raise ToolError(
                f"Tool execution timed out after {tool.timeout_seconds} seconds",
                task_id=str(task.id),
                code="TOOL_TIMEOUT"
            )

        return result

    async def _update_invocation_success(
        self,
        invocation: ToolInvocation,
        result: Dict[str, Any]
    ) -> None:
        """Update invocation with successful result."""
        invocation.status = ToolInvocationStatus.COMPLETED
        invocation.completed_at = datetime.now(timezone.utc)
        if invocation.started_at:
            invocation.duration_ms = int(
                (invocation.completed_at - invocation.started_at).total_seconds() * 1000
            )
        invocation.output_result = result
        await self.session.commit()

    async def _handle_execution_error(
        self,
        invocation: ToolInvocation,
        tool: Tool,
        error: Exception
    ) -> None:
        """Handle execution error and update invocation."""
        invocation.status = ToolInvocationStatus.FAILED
        invocation.completed_at = datetime.now(timezone.utc)
        if invocation.started_at:
            invocation.duration_ms = int(
                (invocation.completed_at - invocation.started_at).total_seconds() * 1000
            )
        invocation.error_message = str(error)
        invocation.error_code = getattr(error, 'code', 'EXECUTION_ERROR')
        
        await self.session.commit()

    def _is_retryable(self, tool: Tool, error: Exception) -> bool:
        """Check if error is retryable."""
        if not tool.retryable_errors:
            return False
        error_code = getattr(error, 'code', 'EXECUTION_ERROR')
        return error_code in tool.retryable_errors

    async def _check_idempotency(self, idempotency_key: str) -> Optional[ToolInvocation]:
        """Check if idempotent execution already exists."""
        result = await self.session.execute(
            select(ToolInvocation).where(ToolInvocation.idempotency_key == idempotency_key)
        )
        return result.scalar_one_or_none()

    async def _record_invocation_failure(
        self,
        task_id: uuid.UUID,
        user_id: uuid.UUID,
        tool_id: uuid.UUID,
        capability_id: uuid.UUID,
        input_args: Dict[str, Any],
        idempotency_key: Optional[str],
        error_code: str,
        error_message: str,
        turn_number: int = 1,
        field_errors: Optional[List[Dict[str, Any]]] = None
    ) -> None:
        """Record failed invocation for audit."""
        invocation = ToolInvocation(
            task_id=task_id,
            user_id=user_id,
            tool_id=tool_id,
            capability_id=capability_id,
            invocation_id=f"inv_{uuid.uuid4().hex[:16]}",
            idempotency_key=idempotency_key,
            input_args=input_args,
            permission_decision="denied" if error_code == "PERMISSION_DENIED" else "error",
            permission_reason=error_message,
            status=ToolInvocationStatus.FAILED,
            started_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
            duration_ms=0,
            error_code=error_code,
            error_message=error_message,
            turn_number=turn_number,
            metadata={"field_errors": field_errors} if field_errors else None,
        )
        self.session.add(invocation)
        await self.session.commit()


class ToolNotFoundError(Exception):
    """Tool not found error."""
    def __init__(self, identifier: str):
        super().__init__(f"Tool not found: {identifier}")
        self.identifier = identifier


class ToolError(Exception):
    """Tool execution error."""
    def __init__(self, message: str, task_id: str = "", code: str = "TOOL_ERROR"):
        super().__init__(message)
        self.task_id = task_id
        self.code = code