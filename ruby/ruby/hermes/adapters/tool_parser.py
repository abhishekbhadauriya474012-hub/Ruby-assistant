"""Ruby Tool Call Parser - Parse Nemotron tool calls from model responses"""

import json
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
from enum import Enum

from ruby.hermes.adapters.model import ModelToolCall


class ToolCallParseError(Exception):
    """Exception raised when tool call parsing fails."""
    def __init__(self, message: str, raw_data: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.raw_data = raw_data


class ToolCallParseResult(Enum):
    """Result of tool call parsing."""
    SUCCESS = "success"
    NO_TOOL_CALLS = "no_tool_calls"
    MALFORMED = "malformed"
    INVALID_ARGUMENTS = "invalid_arguments"


@dataclass
class ParsedToolCall:
    """A parsed and validated tool call from the model."""
    id: str
    name: str
    arguments: Dict[str, Any]
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolCallParseResultData:
    """Result of parsing tool calls from a model response."""
    result: ToolCallParseResult
    tool_calls: List[ParsedToolCall] = field(default_factory=list)
    error: Optional[str] = None
    raw_response: Optional[Dict[str, Any]] = None


def parse_tool_calls(response_data: Dict[str, Any]) -> ToolCallParseResultData:
    """
    Parse tool calls from a Nemotron/OpenAI-compatible model response.
    
    Args:
        response_data: The raw response data from the model API
        
    Returns:
        ToolCallParseResultData with parsed tool calls or error information
    """
    try:
        # Extract choices from response
        choices = response_data.get("choices", [])
        if not choices:
            return ToolCallParseResultData(
                result=ToolCallParseResult.NO_TOOL_CALLS,
                error="No choices in response",
                raw_response=response_data
            )
        
        choice = choices[0]
        message = choice.get("message", {})
        
        # Check for tool calls
        tool_calls = message.get("tool_calls")
        if not tool_calls:
            # Check finish reason
            finish_reason = choice.get("finish_reason")
            if finish_reason == "tool_calls":
                return ToolCallParseResultData(
                    result=ToolCallParseResult.MALFORMED,
                    error="finish_reason indicates tool_calls but none found",
                    raw_response=response_data
                )
            return ToolCallParseResultData(
                result=ToolCallParseResult.NO_TOOL_CALLS,
                raw_response=response_data
            )
        
        # Parse each tool call
        parsed_calls = []
        for tc in tool_calls:
            try:
                # Validate required fields
                tc_id = tc.get("id")
                if not tc_id:
                    raise ToolCallParseError("Missing tool call id", tc)
                
                function = tc.get("function")
                if not function:
                    raise ToolCallParseError("Missing function in tool call", tc)
                
                name = function.get("name")
                if not name:
                    raise ToolCallParseError("Missing function name", function)
                
                arguments_str = function.get("arguments", "{}")
                try:
                    arguments = json.loads(arguments_str) if isinstance(arguments_str, str) else arguments_str
                    if not isinstance(arguments, dict):
                        raise ToolCallParseError("Arguments must be a JSON object", function)
                except json.JSONDecodeError as e:
                    raise ToolCallParseError(f"Invalid JSON in arguments: {e}", function)
                
                parsed_calls.append(ParsedToolCall(
                    id=tc_id,
                    name=name,
                    arguments=arguments,
                    raw=tc
                ))
            except ToolCallParseError:
                raise
            except Exception as e:
                return ToolCallParseResultData(
                    result=ToolCallParseResult.MALFORMED,
                    error=f"Failed to parse tool call: {str(e)}",
                    raw_response=response_data
                )
        
        return ToolCallParseResultData(
            result=ToolCallParseResult.SUCCESS,
            tool_calls=parsed_calls,
            raw_response=response_data
        )
        
    except Exception as e:
        return ToolCallParseResultData(
            result=ToolCallParseResult.MALFORMED,
            error=f"Unexpected error during parsing: {str(e)}",
            raw_response=response_data
        )


def parse_streaming_tool_calls(chunks: List[Dict[str, Any]]) -> List[ParsedToolCall]:
    """
    Parse tool calls from streaming response chunks.
    
    Accumulates tool call deltas across chunks and returns complete tool calls.
    """
    # Accumulate tool call deltas
    tool_call_accumulator: Dict[str, Dict[str, Any]] = {}
    
    for chunk in chunks:
        choices = chunk.get("choices", [])
        if not choices:
            continue
        
        delta = choices[0].get("delta", {})
        tool_calls_delta = delta.get("tool_calls")
        if not tool_calls:
            continue
        
        for tc_delta in tool_calls_delta:
            tc_index = tc_delta.get("index")
            if tc_index is None:
                continue
            
            if tc_index not in tool_call_accumulator:
                tool_call_accumulator[tc_index] = {
                    "id": "",
                    "name": "",
                    "arguments": ""
                }
            
            tc_acc = tool_call_accumulator[tc_index]
            
            if "id" in tc_delta:
                tc_acc["id"] = tc_delta["id"]
            if "function" in tc_delta:
                func = tc_delta["function"]
                if "name" in func:
                    tc_acc["name"] = func["name"]
                if "arguments" in func:
                    tc_acc["arguments"] += func["arguments"]
    
    # Parse accumulated tool calls
    parsed_calls = []
    for idx, tc_acc in tool_call_accumulator.items():
        if not tc_acc["id"] or not tc_acc["name"]:
            continue
        
        try:
            arguments = json.loads(tc_acc["arguments"]) if tc_acc["arguments"] else {}
            if not isinstance(arguments, dict):
                arguments = {}
        except json.JSONDecodeError:
            arguments = {}
        
        parsed_calls.append(ParsedToolCall(
            id=tc_acc["id"],
            name=tc_acc["name"],
            arguments=arguments,
            raw={}
        ))
    
    return parsed_calls


def convert_tool_to_openai_format(tool: "Tool") -> Dict[str, Any]:
    """
    Convert a registered Tool to OpenAI-compatible tool definition format.
    
    Args:
        tool: A registered Tool model instance
        
    Returns:
        OpenAI-compatible tool definition dictionary
    """
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": tool.input_schema
        }
    }


def convert_tools_to_openai_format(tools: List["Tool"]) -> List[Dict[str, Any]]:
    """
    Convert a list of registered Tools to OpenAI-compatible tool definitions.
    
    Args:
        tools: List of registered Tool model instances
        
    Returns:
        List of OpenAI-compatible tool definition dictionaries
    """
    return [convert_tool_to_openai_format(tool) for tool in tools]