"""Ruby Tools - API Router"""

import uuid
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ruby.database.connection import get_db_session
from ruby.core.exceptions import (
    ToolError,
    ToolNotFoundError,
    ValidationError,
    ConflictError,
    CapabilityError,
    PermissionError,
)
from ruby.database.models import ToolStatus, ToolRiskLevel
from ruby.app.tools.models import (
    ToolCreate,
    ToolUpdate,
    ToolResponse,
    ToolListResponse,
    ToolExecutionRequest,
    ToolExecutionResponse,
    ToolInvocationResponse,
)
from ruby.app.tools.service import (
    ToolService,
    ToolExecutionService,
    ToolNotFoundError as ServiceToolNotFoundError,
    SchemaValidationError,
)
from ruby.app.auth.dependencies import get_current_user
from ruby.database.models import User


router = APIRouter(prefix="/tools", tags=["tools"])


@router.post("", response_model=ToolResponse, status_code=status.HTTP_201_CREATED)
async def create_tool(
    tool_data: ToolCreate,
    session: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
):
    """Register a new tool (superuser only)."""
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only superusers can register tools"
        )

    tool_service = ToolService(session)
    try:
        tool = await tool_service.register_tool(tool_data)
        return ToolResponse.model_validate(tool)
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except ValidationError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    except CapabilityError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("", response_model=ToolListResponse)
async def list_tools(
    capability_id: Optional[uuid.UUID] = Query(None),
    status: Optional[ToolStatus] = Query(None),
    enabled: Optional[bool] = Query(None),
    risk_level: Optional[ToolRiskLevel] = Query(None),
    tags: Optional[List[str]] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    session: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
):
    """List registered tools."""
    tool_service = ToolService(session)
    result = await tool_service.list_tools(
        capability_id=capability_id,
        status=status,
        enabled=enabled,
        risk_level=risk_level,
        tags=tags,
        page=page,
        page_size=page_size
    )
    return result


@router.get("/{tool_id}", response_model=ToolResponse)
async def get_tool(
    tool_id: uuid.UUID,
    session: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
):
    """Get a specific tool by ID."""
    tool_service = ToolService(session)
    try:
        tool = await tool_service.get_tool(tool_id)
        return ToolResponse.model_validate(tool)
    except ServiceToolNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.patch("/{tool_id}", response_model=ToolResponse)
async def update_tool(
    tool_id: uuid.UUID,
    tool_data: ToolUpdate,
    session: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
):
    """Update a tool (superuser only)."""
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only superusers can update tools"
        )

    tool_service = ToolService(session)
    try:
        tool = await tool_service.update_tool(tool_id, tool_data)
        return ToolResponse.model_validate(tool)
    except ServiceToolNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValidationError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))


@router.delete("/{tool_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tool(
    tool_id: uuid.UUID,
    session: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
):
    """Delete a tool (superuser only)."""
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only superusers can delete tools"
        )

    tool_service = ToolService(session)
    try:
        await tool_service.delete_tool(tool_id)
    except ServiceToolNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


# Tool Execution
@router.post("/execute", response_model=ToolExecutionResponse)
async def execute_tool(
    task_id: uuid.UUID,
    request: ToolExecutionRequest,
    session: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
):
    """Execute a tool through the controlled execution path."""
    execution_service = ToolExecutionService(session)
    try:
        result = await execution_service.execute_tool(
            task_id=task_id,
            user_id=current_user.id,
            request=request
        )
        return result
    except ToolError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": str(e), "code": e.code, "task_id": e.task_id}
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": str(e), "code": "INTERNAL_ERROR"}
        )


@router.get("/{tool_id}/invocations", response_model=List[ToolInvocationResponse])
async def list_tool_invocations(
    tool_id: uuid.UUID,
    task_id: Optional[uuid.UUID] = Query(None),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    session: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
):
    """List tool invocations (filtered by user's tasks)."""
    from ruby.database.models import ToolInvocation, ToolInvocationStatus
    from sqlalchemy import select, func

    query = select(ToolInvocation).where(ToolInvocation.tool_id == tool_id)

    if task_id:
        query = query.where(ToolInvocation.task_id == task_id)
    if status:
        query = query.where(ToolInvocation.status == ToolInvocationStatus(status))

    # Filter by user's tasks
    query = query.where(ToolInvocation.user_id == current_user.id)

    count_query = select(func.count()).select_from(query.subquery())
    total_result = await session.execute(count_query)
    total = total_result.scalar()

    query = query.order_by(ToolInvocation.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await session.execute(query)
    invocations = result.scalars().all()

    return [ToolInvocationResponse.model_validate(i) for i in invocations]