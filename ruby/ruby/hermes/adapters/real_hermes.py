"""Ruby Hermes Adapter - Real Hermes Runtime Integration via Subprocess"""

import asyncio
import json
import os
import uuid
import shlex
from typing import Any, Dict, Optional, AsyncGenerator, List
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import structlog

from ruby.hermes.adapters.base import (
    HermesAdapter,
    HermesTaskStatus,
    HermesTaskRequest,
    HermesTaskResult,
    HermesTaskProgress,
)

from ruby.hermes.adapters.tool_parser import parse_tool_calls

logger = structlog.get_logger(__name__)


class HermesAPIError(Exception):
    """Exception raised for Hermes execution errors."""
    def __init__(self, message: str, exit_code: int = 1, stderr: str = ""):
        super().__init__(message)
        self.exit_code = exit_code
        self.stderr = stderr


@dataclass
class HermesTaskState:
    """Internal tracking of task state in Hermes."""
    task_id: uuid.UUID
    status: HermesTaskStatus = HermesTaskStatus.PENDING
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    events: List[Dict[str, Any]] = field(default_factory=list)
    tokens_used: int = 0
    tool_calls: int = 0
    created_at: datetime = field(default_factory=lambda: datetime.now())
    updated_at: datetime = field(default_factory=lambda: datetime.now())
    progress_subscribers: List[asyncio.Queue] = field(default_factory=list)


class RealHermesAdapter(HermesAdapter):
    """Real Hermes adapter connecting to Hermes Agent Runtime via CLI subprocess."""
    
    def __init__(
        self,
        command: str = "hermes",
        timeout_seconds: int = 300,
        max_retries: int = 0,
        env: Optional[Dict[str, str]] = None,
    ):
        self.command = command
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.env = env or os.environ.copy()
        
        self._running = False
        self._tasks: Dict[uuid.UUID, HermesTaskState] = {}
        self._processes: Dict[uuid.UUID, asyncio.subprocess.Process] = {}
        
    async def start(self) -> None:
        """Start the adapter and verify Hermes CLI availability."""
        if self._running:
            return
        
        try:
            healthy = await self.health_check()
            if not healthy:
                raise RuntimeError("Hermes CLI health check failed - 'hermes' command not found or not working")
            self._running = True
            logger.info("Hermes adapter started successfully", command=self.command)
        except Exception as e:
            logger.error("Failed to start Hermes adapter", error=str(e))
            raise
    
    async def submit_task(self, request: HermesTaskRequest) -> HermesTaskResult:
        """Submit a task to Hermes for execution via CLI subprocess."""
        if not self._running:
            await self.start()
        
        # Create internal task state
        task_state = HermesTaskState(
            task_id=request.task_id,
            status=HermesTaskStatus.PENDING,
        )
        self._tasks[request.task_id] = task_state
        
        try:
            # Build the prompt from task and context
            prompt = self._build_prompt(request)
            
            # Extract tools from capabilities
            tools = self._extract_tools_from_capabilities(request.capabilities)
            
            # Submit to Hermes via CLI with tool calling support
            result = await self._execute_hermes(request.task_id, prompt, tools)
            
            # Parse result
            task_state.status = HermesTaskStatus(result.get("status", "failed"))
            task_state.result = result.get("result")
            task_state.error = result.get("error")
            task_state.tokens_used = result.get("tokens_used", 0)
            task_state.tool_calls = result.get("tool_calls", 0)
            task_state.updated_at = datetime.now()
            
            # Notify progress subscribers
            await self._notify_progress(request.task_id, HermesTaskProgress(
                task_id=request.task_id,
                status=task_state.status,
                progress=1.0 if task_state.status in (HermesTaskStatus.COMPLETED, HermesTaskStatus.FAILED, HermesTaskStatus.CANCELLED) else 0.5,
                message=result.get("message", "Task completed"),
                data=result.get("data"),
            ))
            
            return HermesTaskResult(
                task_id=request.task_id,
                status=task_state.status,
                result=task_state.result,
                error=task_state.error,
                events=task_state.events,
                tokens_used=task_state.tokens_used,
                tool_calls=task_state.tool_calls,
            )
            
        except Exception as e:
            task_state.status = HermesTaskStatus.FAILED
            task_state.error = str(e)
            task_state.updated_at = datetime.now()
            
            await self._notify_progress(request.task_id, HermesTaskProgress(
                task_id=request.task_id,
                status=HermesTaskStatus.FAILED,
                progress=1.0,
                message=f"Submission failed: {e}",
            ))
            
            return HermesTaskResult(
                task_id=request.task_id,
                status=HermesTaskStatus.FAILED,
                error=str(e),
            )
    
    def _extract_tools_from_capabilities(self, capabilities: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract tool definitions from capabilities."""
        tools = []
        if capabilities:
            for cap in capabilities.get("available", []):
                cap_name = cap.get("name")
                if cap_name and "tools" in cap:
                    for tool in cap["tools"]:
                        tool_def = {
                            "type": "function",
                            "function": {
                                "name": tool.get("name"),
                                "description": tool.get("description", ""),
                                "parameters": tool.get("input_schema", {"type": "object", "properties": {}})
                            }
                        }
                        tools.append(tool_def)
        return tools
    
    async def _handle_tool_calls(self, task_id: uuid.UUID, tool_calls_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Handle tool calls by executing them through the ToolExecutionService."""
        from ruby.app.tools.executor import ToolCallExecutor
        from ruby.app.tools.service import ToolService
        from ruby.app.capabilities.service import CapabilityService
        from ruby.app.permissions.service import PermissionService
        from ruby.app.tasks.service import TaskService
        
        # Create a temporary session for tool execution
        from ruby.database.connection import get_database_manager
        db_manager = get_database_manager()
        
        results = []
        
        async with db_manager.session() as session:
            tool_service = ToolService(session)
            capability_service = CapabilityService(session)
            permission_service = PermissionService(session)
            task_service = TaskService(session)
            
            executor = ToolCallExecutor(session)
            
            for tc in tool_calls_data:
                tool_call_id = tc.get("id", "")
                tool_name = tc.get("name", "")
                arguments = tc.get("arguments", {})
                
                if not tool_call_id or not tool_name:
                    results.append({
                        "tool_call_id": tool_call_id,
                        "name": tool_name,
                        "error": "Missing tool_call_id or tool_name",
                        "success": False,
                    })
                    continue
                
                # Get the tool by name
                try:
                    tool = await tool_service.get_tool_by_name(tool_name)
                except Exception:
                    results.append({
                        "tool_call_id": tool_call_id,
                        "name": tool_name,
                        "error": f"Tool not found: {tool_name}",
                        "success": False,
                    })
                    continue
                
                # Get the task to get user_id and task_id
                # We need to get the task from the database
                # For now, we'll create a mock execution request
                # In a real scenario, we'd get the task from the database
                # For now, we'll execute the tool directly
                
                # Execute the tool
                try:
                    # Create an execution request
                    from ruby.app.tools.models import ToolExecutionRequest
                    request = ToolExecutionRequest(
                        tool_id=tool.id,
                        input_args=arguments,
                        idempotency_key=None,
                        confirmation_provided=False,
                    )
                    
                    # We need a task_id and user_id - get from the task
                    from ruby.database.models import Task
                    from sqlalchemy import select
                    result = await session.execute(select(Task).where(Task.id == task_id))
                    task = result.scalar_one_or_none()
                    
                    if not task:
                        results.append({
                            "tool_call_id": tool_call_id,
                            "name": tool_name,
                            "error": "Task not found",
                            "success": False,
                        })
                        continue
                    
                    execution_service = ToolExecutionService(session)
                    result = await execution_service.execute_tool(
                        task_id=task.id,
                        user_id=task.user_id,
                        request=request
                    )
                    
                    results.append({
                        "tool_call_id": tool_call_id,
                        "name": tool_name,
                        "result": result.result,
                        "error": result.error,
                        "success": result.success,
                        "invocation_id": result.invocation_id,
                        "duration_ms": result.duration_ms,
                    })
                except Exception as e:
                    results.append({
                        "tool_call_id": tool_call_id,
                        "name": tool_name,
                        "error": str(e),
                        "success": False,
                    })
            
        return results
    
    def _build_prompt(self, request: HermesTaskRequest) -> str:
        """Build the prompt for Hermes from task and context."""
        parts = []
        
        # System policy
        parts.append("You are Ruby, a personal AI assistant. Respect user permissions and privacy. Only use capabilities you are authorized to use. Maintain user context across interactions.")
        
        # Task information
        parts.append(f"\nTask: {request.title}")
        if request.description:
            parts.append(f"Description: {request.description}")
        
        # Context
        if request.context:
            parts.append(f"\nContext: {json.dumps(request.context, indent=2)}")
        
        # Available capabilities
        if request.capabilities:
            cap_names = [c.get("name", "") for c in request.capabilities.get("available", []) if c.get("name")]
            if cap_names:
                parts.append(f"\nAvailable capabilities: {', '.join(cap_names)}")
        
        # Available tools with schemas
        if request.capabilities:
            tools = []
            for cap in request.capabilities.get("available", []):
                cap_name = cap.get("name")
                if cap_name:
                    # Add tool information if available
                    if "tools" in cap:
                        for tool in cap["tools"]:
                            tool_def = {
                                "type": "function",
                                "function": {
                                    "name": tool.get("name"),
                                    "description": tool.get("description", ""),
                                    "parameters": tool.get("input_schema", {"type": "object", "properties": {}})
                                }
                            }
                            tools.append(tool_def)
            if tools:
                parts.append(f"\nAvailable tools: {json.dumps(tools, indent=2)}")
                parts.append("\nTo use a tool, respond with a tool call in the following format:")
                parts.append('{"tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "tool_name", "arguments": {"arg1": "value1"}}}]}')
        
        # Permissions
        if request.permissions:
            parts.append(f"\nPermissions: {json.dumps(request.permissions, indent=2)}")
        
        # Budget
        if request.budget:
            parts.append(f"\nBudget: {json.dumps(request.budget, indent=2)}")
        
        return "\n".join(parts)
    
    async def _execute_hermes(self, task_id: uuid.UUID, prompt: str, tools: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """Execute Hermes via CLI subprocess and parse JSONL output with tool calling support."""
        cmd = [
            self.command,
            "chat",
            "-q", prompt,
            "--oneshot",
            "--format", "stream-json",
        ]
        
        logger.info("Executing Hermes", task_id=str(task_id), command=" ".join(cmd))
        
        # Create task state for tracking
        if task_id not in self._tasks:
            self._tasks[task_id] = HermesTaskState(task_id=task_id)
        task_state = self._tasks[task_id]
        task_state.status = HermesTaskStatus.RUNNING
        
        # Create subprocess
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=self.env,
        )
        
        self._processes[task_id] = process
        task_state.status = HermesTaskStatus.RUNNING
        
        # Notify started
        await self._notify_progress(task_id, HermesTaskProgress(
            task_id=task_id,
            status=HermesTaskStatus.RUNNING,
            progress=0.1,
            message="Hermes execution started",
        ))
        
        try:
            # Read stdout line by line (JSONL)
            accumulated_text = ""
            tokens_used = 0
            tool_calls = 0
            session_id = None
            exit_code = None
            
            stdout_lines = []
            
            async def read_stdout():
                nonlocal accumulated_text, tokens_used, session_id, exit_code
                while True:
                    line = await process.stdout.readline()
                    if not line:
                        break
                    line = line.decode('utf-8', errors='replace').strip()
                    if not line:
                        continue
                    
                    stdout_lines.append(line)
                    
                    try:
                        event = json.loads(line)
                        event_type = event.get("type", "")
                        
                        if event_type == "text":
                            text = event.get("text", "")
                            accumulated_text += text
                            
                        elif event_type == "result":
                            exit_code = event.get("exit_code", 0)
                            session_id = event.get("session_id")
                            tokens = event.get("tokens", {})
                            tokens_used = tokens.get("total", 0)
                            
                        elif event_type == "tool_calls":
                            # Handle tool calls from the model
                            tool_calls_data = event.get("tool_calls", [])
                            if tool_calls_data:
                                # Parse and execute tool calls
                                tool_results = await self._handle_tool_calls(task_id, tool_calls_data)
                                # For Phase 4.1, we return the tool results as part of the completion
                                # In a multi-turn scenario (Phase 4.2), we'd feed results back to the model
                                return {
                                    "status": "completed",
                                    "result": {
                                        "output": accumulated_text or "Task completed successfully",
                                        "session_id": session_id,
                                        "tool_results": tool_results
                                    },
                                    "tokens_used": tokens_used,
                                    "tool_calls": len(tool_calls_data),
                                }
                            
                        elif event_type == "system":
                            # System events (init, etc.)
                            pass
                        
                        # Notify progress
                        await self._notify_progress(task_id, HermesTaskProgress(
                            task_id=task_id,
                            status=HermesTaskStatus.RUNNING,
                            progress=0.5,
                            message=f"Hermes: {event_type}",
                            data=event,
                        ))
                        
                    except json.JSONDecodeError:
                        # Not valid JSON, skip
                        pass
            
            # Read stderr in parallel
            stderr_lines = []
            async def read_stderr():
                nonlocal stderr_lines
                while True:
                    line = await process.stderr.readline()
                    if not line:
                        break
                    stderr_lines.append(line.decode('utf-8', errors='replace').strip())
            
            # Run both readers concurrently with timeout
            await asyncio.wait_for(asyncio.gather(read_stdout(), read_stderr()), timeout=self.timeout_seconds + 30)
            
            # Wait for process to complete with timeout
            exit_code = await asyncio.wait_for(process.wait(), timeout=self.timeout_seconds + 30)
            
            stderr_output = "\n".join(stderr_lines)
            
            # Check exit code
            if exit_code != 0:
                error_msg = f"Hermes process exited with code {exit_code}"
                if stderr_output:
                    error_msg += f": {stderr_output[:500]}"
                raise HermesAPIError(error_msg, exit_code=exit_code, stderr=stderr_output)
            
            # If no explicit result event, use accumulated text
            if exit_code == 0:
                result_text = accumulated_text.strip()
                if not result_text and stdout_lines:
                    # Try to extract from last lines
                    for line in reversed(stdout_lines):
                        try:
                            event = json.loads(line)
                            if event.get("type") == "result":
                                return {
                                    "status": "completed",
                                    "result": {"output": event.get("text", ""), "session_id": event.get("session_id")},
                                    "tokens_used": event.get("tokens", {}).get("total", 0),
                                    "tool_calls": 0,
                                }
                        except json.JSONDecodeError:
                            continue
                
                return {
                    "status": "completed",
                    "result": {
                        "output": accumulated_text or "Task completed successfully",
                        "session_id": session_id,
                    },
                    "tokens_used": tokens_used,
                    "tool_calls": tool_calls,
                }
            
        except asyncio.TimeoutError:
            # Timeout - kill process
            if process.returncode is None:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), timeout=5.0)
                except asyncio.TimeoutError:
                    process.kill()
                    await process.wait()
            raise HermesAPIError("Hermes execution timed out", exit_code=-1, stderr="Execution timed out")
        except asyncio.CancelledError:
            # Cancellation - kill process
            if process.returncode is None:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), timeout=5.0)
                except asyncio.TimeoutError:
                    process.kill()
                    await process.wait()
            raise
        finally:
            if task_id in self._processes:
                del self._processes[task_id]
    
    async def get_task_status(self, task_id: uuid.UUID) -> HermesTaskStatus:
        """Get the current status of a task."""
        if task_id in self._tasks:
            return self._tasks[task_id].status
        return HermesTaskStatus.PENDING
    
    async def cancel_task(self, task_id: uuid.UUID) -> bool:
        """Cancel a running task."""
        if task_id in self._processes:
            process = self._processes[task_id]
            if process.returncode is None:
                try:
                    process.terminate()
                    try:
                        await asyncio.wait_for(process.wait(), timeout=5.0)
                    except asyncio.TimeoutError:
                        process.kill()
                        await process.wait()
                except ProcessLookupError:
                    pass
                return True
        return False
    
    async def get_task_result(self, task_id: uuid.UUID) -> HermesTaskResult:
        """Get the final result of a task."""
        if task_id in self._tasks:
            state = self._tasks[task_id]
            return HermesTaskResult(
                task_id=task_id,
                status=state.status,
                result=state.result,
                error=state.error,
                events=state.events,
                tokens_used=state.tokens_used,
                tool_calls=state.tool_calls,
            )
        
        return HermesTaskResult(
            task_id=task_id,
            status=HermesTaskStatus.FAILED,
            error="Task not found",
        )
    
    async def subscribe_progress(self, task_id: uuid.UUID) -> AsyncGenerator[HermesTaskProgress, None]:
        """Subscribe to task progress updates."""
        if task_id not in self._tasks:
            self._tasks[task_id] = HermesTaskState(task_id=task_id)
        
        queue: asyncio.Queue = asyncio.Queue()
        self._tasks[task_id].progress_subscribers.append(queue)
        
        try:
            # Send initial status
            state = self._tasks[task_id]
            yield HermesTaskProgress(
                task_id=task_id,
                status=state.status,
                progress=0.0,
                message="Subscribed to progress updates",
            )
            
            while True:
                progress = await queue.get()
                yield progress
                
                if progress.status in (HermesTaskStatus.COMPLETED, HermesTaskStatus.FAILED, HermesTaskStatus.CANCELLED):
                    break
        finally:
            if queue in self._tasks[task_id].progress_subscribers:
                self._tasks[task_id].progress_subscribers.remove(queue)
    
    async def _notify_progress(self, task_id: uuid.UUID, progress: HermesTaskProgress) -> None:
        """Notify all subscribers of progress update."""
        if task_id in self._tasks:
            for queue in self._tasks[task_id].progress_subscribers:
                try:
                    queue.put_nowait(progress)
                except asyncio.QueueFull:
                    pass  # Subscriber too slow, drop update
    
    async def health_check(self) -> bool:
        """Check if Hermes CLI is available."""
        try:
            process = await asyncio.create_subprocess_exec(
                self.command, "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=self.env,
            )
            await asyncio.wait_for(process.wait(), timeout=10.0)
            return process.returncode == 0
        except Exception:
            return False
    
    async def close(self) -> None:
        """Close the adapter and clean up processes."""
        self._running = False
        # Terminate any running processes
        for task_id, process in self._processes.items():
            if process.returncode is None:
                try:
                    process.terminate()
                    await asyncio.wait_for(process.wait(), timeout=5.0)
                except asyncio.TimeoutError:
                    process.kill()
                    await process.wait()
                except ProcessLookupError:
                    pass
        self._processes.clear()
        self._tasks.clear()
        logger.info("Hermes adapter closed")


class HermesExecutionError(Exception):
    """Exception raised for Hermes execution errors."""
    pass