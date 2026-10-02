"""Unit tests for Ruby ToolService."""

import uuid

import pytest

from ruby.app.tools.models import ToolCreate, ToolUpdate
from ruby.app.tools.service import ToolService, ToolNotFoundError
from ruby.database.models import ToolStatus, ToolRiskLevel
from ruby.core.exceptions import ConflictError, CapabilityError, ValidationError
from ruby.app.capabilities.models import CapabilityCreate, CapabilityStatus, CapabilityRiskLevel


class TestToolService:
    """Test ToolService registry operations."""

    def test_tool_service_fixture(self, tool_service: ToolService):
        """Verify ToolService fixture is available."""
        assert isinstance(tool_service, ToolService)

    def test_tool_create_model(self):
        """Verify ToolCreate accepts a valid tool definition."""
        capability_id = uuid.uuid4()

        tool_data = ToolCreate(
            name="test_tool",
            display_name="Test Tool",
            version="1.0.0",
            description="Test tool for Phase 3.",
            capability_id=capability_id,
            input_schema={
                "type": "object",
                "properties": {
                    "message": {"type": "string"},
                },
                "required": ["message"],
            },
            output_schema={
                "type": "object",
                "properties": {
                    "result": {"type": "string"},
                },
                "required": ["result"],
            },
            risk_level=ToolRiskLevel.LOW,
            implementation="ruby.tools.system_info:get_system_info",
        )

        assert tool_data.name == "test_tool"
        assert tool_data.version == "1.0.0"
        assert tool_data.capability_id == capability_id
        assert tool_data.enabled is True
        assert tool_data.status == ToolStatus.ACTIVE

    def test_tool_update_model(self):
        """Verify ToolUpdate accepts registry updates."""
        update = ToolUpdate(
            display_name="Updated Test Tool",
            version="2.0.0",
            status=ToolStatus.INACTIVE,
            enabled=False,
            timeout_seconds=60,
        )

        assert update.display_name == "Updated Test Tool"
        assert update.version == "2.0.0"
        assert update.status == ToolStatus.INACTIVE
        assert update.enabled is False
        assert update.timeout_seconds == 60

    def test_schema_validation_requires_type(
        self,
        tool_service: ToolService,
    ):
        """Schema validation must require a JSON Schema type."""
        with pytest.raises(Exception):
            tool_service._validate_schema(
                {"properties": {}},
                "input_schema",
            )

    def test_schema_validation_accepts_valid_schema(
        self,
        tool_service: ToolService,
    ):
        """A schema containing type should pass basic validation."""
        tool_service._validate_schema(
            {
                "type": "object",
                "properties": {
                    "message": {"type": "string"},
                },
            },
            "input_schema",
        )

    def test_schema_validation_rejects_non_dict(
        self,
        tool_service: ToolService,
    ):
        """Schema must be a dictionary."""
        with pytest.raises(Exception):
            tool_service._validate_schema(
                "invalid-schema",
                "input_schema",
            )

    def test_implementation_validation_accepts_importable_module(
        self,
        tool_service: ToolService,
    ):
        """An importable implementation module should pass validation."""
        tool_service._validate_implementation(
            "ruby.tools.system_info:get_system_info"
        )

    def test_implementation_validation_rejects_invalid_path(
        self,
        tool_service: ToolService,
    ):
        """An invalid implementation path should be rejected."""
        with pytest.raises(Exception):
            tool_service._validate_implementation(
                "ruby.nonexistent.module:function"
            )

    # ===== Database-backed registry operation tests =====

    @pytest.mark.asyncio
    async def test_register_tool(
        self,
        tool_service: ToolService,
        capability_service,
    ):
        """Test registering a valid tool against an ACTIVE capability."""
        # First create an ACTIVE capability
        capability_data = CapabilityCreate(
            name="test.tool_capability",
            display_name="Tool Test Capability",
            version="1.0.0",
            description="Capability for tool testing",
            status=CapabilityStatus.ACTIVE,
            required_actions=["read_only"],
            risk_level=CapabilityRiskLevel.LOW,
        )
        capability = await capability_service.register_capability(capability_data)

        tool_data = ToolCreate(
            name="test_register_tool",
            display_name="Register Test Tool",
            version="1.0.0",
            description="Test tool for registration",
            capability_id=capability.id,
            input_schema={
                "type": "object",
                "properties": {
                    "message": {"type": "string"},
                },
                "required": ["message"],
            },
            output_schema={
                "type": "object",
                "properties": {
                    "result": {"type": "string"},
                },
                "required": ["result"],
            },
            risk_level=ToolRiskLevel.LOW,
            implementation="ruby.tools.system_info:get_system_info",
        )

        tool = await tool_service.register_tool(tool_data)

        assert tool.id is not None
        assert tool.name == "test_register_tool"
        assert tool.display_name == "Register Test Tool"
        assert tool.version == "1.0.0"
        assert tool.capability_id == capability.id
        assert tool.status == ToolStatus.ACTIVE
        assert tool.enabled is True

    @pytest.mark.asyncio
    async def test_register_duplicate_tool(
        self,
        tool_service: ToolService,
        capability_service,
    ):
        """Registering a tool with the same name should raise ConflictError."""
        capability_data = CapabilityCreate(
            name="test.duplicate_capability",
            display_name="Duplicate Capability",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
            required_actions=["read_only"],
            risk_level=CapabilityRiskLevel.LOW,
        )
        capability = await capability_service.register_capability(capability_data)

        tool_data = ToolCreate(
            name="test_duplicate_tool",
            display_name="Duplicate Tool",
            version="1.0.0",
            capability_id=capability.id,
            input_schema={"type": "object", "properties": {}, "required": []},
            risk_level=ToolRiskLevel.LOW,
            implementation="ruby.tools.system_info:get_system_info",
        )

        await tool_service.register_tool(tool_data)

        with pytest.raises(ConflictError):
            await tool_service.register_tool(tool_data)

    @pytest.mark.asyncio
    async def test_get_tool(
        self,
        tool_service: ToolService,
        capability_service,
    ):
        """Test retrieving a tool by UUID."""
        capability_data = CapabilityCreate(
            name="test.get_capability",
            display_name="Get Capability",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
            required_actions=["read_only"],
            risk_level=CapabilityRiskLevel.LOW,
        )
        capability = await capability_service.register_capability(capability_data)

        tool_data = ToolCreate(
            name="test_get_tool",
            display_name="Get Test Tool",
            version="1.0.0",
            capability_id=capability.id,
            input_schema={"type": "object", "properties": {}, "required": []},
            risk_level=ToolRiskLevel.LOW,
            implementation="ruby.tools.system_info:get_system_info",
        )
        created = await tool_service.register_tool(tool_data)

        tool = await tool_service.get_tool(created.id)

        assert tool.id == created.id
        assert tool.name == "test_get_tool"
        assert tool.display_name == "Get Test Tool"

    @pytest.mark.asyncio
    async def test_get_tool_by_name(
        self,
        tool_service: ToolService,
        capability_service,
    ):
        """Test retrieving a tool by name."""
        capability_data = CapabilityCreate(
            name="test.getbyname_capability",
            display_name="Get By Name Capability",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
            required_actions=["read_only"],
            risk_level=CapabilityRiskLevel.LOW,
        )
        capability = await capability_service.register_capability(capability_data)

        tool_data = ToolCreate(
            name="test_getbyname_tool",
            display_name="Get By Name Tool",
            version="1.0.0",
            capability_id=capability.id,
            input_schema={"type": "object", "properties": {}, "required": []},
            risk_level=ToolRiskLevel.LOW,
            implementation="ruby.tools.system_info:get_system_info",
        )
        await tool_service.register_tool(tool_data)

        tool = await tool_service.get_tool_by_name("test_getbyname_tool")

        assert tool.name == "test_getbyname_tool"
        assert tool.display_name == "Get By Name Tool"

    @pytest.mark.asyncio
    async def test_update_tool(
        self,
        tool_service: ToolService,
        capability_service,
    ):
        """Test updating a tool's fields."""
        capability_data = CapabilityCreate(
            name="test.update_capability",
            display_name="Update Capability",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
            required_actions=["read_only"],
            risk_level=CapabilityRiskLevel.LOW,
        )
        capability = await capability_service.register_capability(capability_data)

        tool_data = ToolCreate(
            name="test_update_tool",
            display_name="Update Test Tool",
            version="1.0.0",
            description="Original description",
            capability_id=capability.id,
            input_schema={"type": "object", "properties": {}, "required": []},
            risk_level=ToolRiskLevel.LOW,
            implementation="ruby.tools.system_info:get_system_info",
        )
        created = await tool_service.register_tool(tool_data)

        update_data = ToolUpdate(
            display_name="Updated Display Name",
            version="2.0.0",
            description="Updated description",
            status=ToolStatus.MAINTENANCE,
            enabled=False,
            risk_level=ToolRiskLevel.HIGH,
            timeout_seconds=60,
        )

        updated = await tool_service.update_tool(created.id, update_data)

        assert updated.display_name == "Updated Display Name"
        assert updated.version == "2.0.0"
        assert updated.description == "Updated description"
        assert updated.status == ToolStatus.MAINTENANCE
        assert updated.enabled is False
        assert updated.risk_level == ToolRiskLevel.HIGH
        assert updated.timeout_seconds == 60

    @pytest.mark.asyncio
    async def test_list_tools(
        self,
        tool_service: ToolService,
        capability_service,
    ):
        """Test listing tools with and without filters."""
        capability_data = CapabilityCreate(
            name="test.list_capability",
            display_name="List Capability",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
            required_actions=["read_only"],
            risk_level=CapabilityRiskLevel.LOW,
        )
        capability = await capability_service.register_capability(capability_data)

        # Register 3 tools
        for i in range(3):
            tool_data = ToolCreate(
                name=f"test_list_tool_{i}",
                display_name=f"List Tool {i}",
                version="1.0.0",
                capability_id=capability.id,
                input_schema={"type": "object", "properties": {}, "required": []},
                risk_level=ToolRiskLevel.LOW,
                implementation="ruby.tools.system_info:get_system_info",
            )
            await tool_service.register_tool(tool_data)

        result = await tool_service.list_tools(page=1, page_size=10)

        assert result.total >= 3
        assert len(result.tools) >= 3

    @pytest.mark.asyncio
    async def test_list_tools_with_filters(
        self,
        tool_service: ToolService,
        capability_service,
    ):
        """Test listing tools with various filters."""
        capability_data = CapabilityCreate(
            name="test.filter_capability",
            display_name="Filter Capability",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
            required_actions=["read_only"],
            risk_level=CapabilityRiskLevel.HIGH,
            tags=["important"],
        )
        capability = await capability_service.register_capability(capability_data)

        tool_data = ToolCreate(
            name="test_filter_tool",
            display_name="Filter Test Tool",
            version="1.0.0",
            capability_id=capability.id,
            input_schema={"type": "object", "properties": {}, "required": []},
            risk_level=ToolRiskLevel.HIGH,
            tags=["important"],
            implementation="ruby.tools.system_info:get_system_info",
        )
        await tool_service.register_tool(tool_data)

        # Filter by status
        result = await tool_service.list_tools(status=ToolStatus.ACTIVE)
        assert all(t.status == ToolStatus.ACTIVE for t in result.tools)

        # Filter by enabled
        result = await tool_service.list_tools(enabled=True)
        assert all(t.enabled is True for t in result.tools)

        # Filter by risk level
        result = await tool_service.list_tools(risk_level=ToolRiskLevel.HIGH)
        assert all(t.risk_level == ToolRiskLevel.HIGH for t in result.tools)

        # Filter by capability_id
        result = await tool_service.list_tools(capability_id=capability.id)
        assert all(t.capability_id == capability.id for t in result.tools)

        # Filter by tags
        result = await tool_service.list_tools(tags=["important"])
        assert all("important" in (t.tags or []) for t in result.tools)

    @pytest.mark.asyncio
    async def test_delete_tool(
        self,
        tool_service: ToolService,
        capability_service,
    ):
        """Test deleting a tool."""
        capability_data = CapabilityCreate(
            name="test.delete_capability",
            display_name="Delete Capability",
            version="1.0.0",
            status=CapabilityStatus.ACTIVE,
            required_actions=["read_only"],
            risk_level=CapabilityRiskLevel.LOW,
        )
        capability = await capability_service.register_capability(capability_data)

        tool_data = ToolCreate(
            name="test_delete_tool",
            display_name="Delete Test Tool",
            version="1.0.0",
            capability_id=capability.id,
            input_schema={"type": "object", "properties": {}, "required": []},
            risk_level=ToolRiskLevel.LOW,
            implementation="ruby.tools.system_info:get_system_info",
        )
        created = await tool_service.register_tool(tool_data)

        result = await tool_service.delete_tool(created.id)

        assert result is True

        with pytest.raises(ToolNotFoundError):
            await tool_service.get_tool(created.id)

    @pytest.mark.asyncio
    async def test_register_tool_inactive_capability_raises_error(
        self,
        tool_service: ToolService,
        capability_service,
    ):
        """Registering a tool against an INACTIVE capability should raise CapabilityError."""
        capability_data = CapabilityCreate(
            name="test.inactive_capability",
            display_name="Inactive Capability",
            version="1.0.0",
            status=CapabilityStatus.INACTIVE,
            required_actions=["read_only"],
            risk_level=CapabilityRiskLevel.LOW,
        )
        capability = await capability_service.register_capability(capability_data)

        tool_data = ToolCreate(
            name="test_inactive_cap_tool",
            display_name="Inactive Cap Tool",
            version="1.0.0",
            capability_id=capability.id,
            input_schema={"type": "object", "properties": {}, "required": []},
            risk_level=ToolRiskLevel.LOW,
            implementation="ruby.tools.system_info:get_system_info",
        )

        with pytest.raises(CapabilityError) as exc_info:
            await tool_service.register_tool(tool_data)

        assert exc_info.value.code == "CAPABILITY_NOT_ACTIVE"