"""Example Safe Tool - System Information

This is a read-only, non-destructive tool for Phase 3 verification.
It returns basic system information without any side effects.
"""

import platform
import os
import psutil
from typing import Dict, Any


async def get_system_info(args: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
    """
    Get basic system information.
    
    Args:
        args: Input arguments (unused for this tool)
        context: Execution context with task_id, user_id, etc.
        
    Returns:
        Dictionary with system information
    """
    # Get system info
    system_info = {
        "platform": platform.system(),
        "platform_version": platform.version(),
        "architecture": platform.machine(),
        "processor": platform.processor(),
        "python_version": platform.python_version(),
        "hostname": platform.node(),
    }

    # Get memory info
    memory = psutil.virtual_memory()
    system_info["memory"] = {
        "total_gb": round(memory.total / (1024**3), 2),
        "available_gb": round(memory.available / (1024**3), 2),
        "used_percent": memory.percent,
    }

    # Get disk info
    disk = psutil.disk_usage("/")
    system_info["disk"] = {
        "total_gb": round(disk.total / (1024**3), 2),
        "free_gb": round(disk.free / (1024**3), 2),
        "used_percent": round((disk.used / disk.total) * 100, 1),
    }

    # Get CPU info
    system_info["cpu"] = {
        "count": psutil.cpu_count(),
        "percent": psutil.cpu_percent(interval=0.1),
    }

    # Add execution context (non-sensitive)
    system_info["context"] = {
        "task_id": context.get("task_id"),
        "invocation_id": context.get("invocation_id"),
    }

    return system_info


def get_system_info_sync(args: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
    """Synchronous version for testing."""
    import asyncio
    return asyncio.run(get_system_info(args, context))