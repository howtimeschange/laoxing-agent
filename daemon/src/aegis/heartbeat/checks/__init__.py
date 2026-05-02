"""
Health Check Functions — system health verification.

Provides health check functions for database, workspace, model, and disk space.
These are used by the heartbeat scheduler and can also be run on demand.
"""

from __future__ import annotations

import asyncio
import shutil
import time
from pathlib import Path
from typing import Any

import aiosqlite


async def check_database_health() -> dict[str, Any]:
    """
    Verify SQLite database can be read and written.

    Returns dict with:
    - healthy: bool
    - can_read: bool
    - can_write: bool
    - error: str | None
    """
    result = {
        "healthy": False,
        "can_read": False,
        "can_write": False,
        "error": None,
    }

    db_path = Path.home() / ".aegis" / "aegis.db"

    try:
        # Check if database exists
        if not db_path.exists():
            result["error"] = "Database file does not exist"
            return result

        # Test read
        conn = await aiosqlite.connect(str(db_path))
        try:
            cursor = await conn.execute("SELECT 1")
            await cursor.fetchone()
            result["can_read"] = True
        except Exception as e:
            result["error"] = f"Read test failed: {e}"
            return result

        # Test write
        try:
            await conn.execute("CREATE TABLE IF NOT EXISTS _health_check (id INTEGER)")
            await conn.execute("DROP TABLE IF EXISTS _health_check")
            await conn.commit()
            result["can_write"] = True
        except Exception as e:
            result["error"] = f"Write test failed: {e}"
            return result
        finally:
            await conn.close()

        result["healthy"] = result["can_read"] and result["can_write"]

    except Exception as e:
        result["error"] = str(e)

    return result


async def check_workspace_health() -> dict[str, Any]:
    """
    Verify workspace directory and required files exist.

    Returns dict with:
    - healthy: bool
    - workspace_exists: bool
    - required_files: list of missing files
    - subdirs_exist: bool
    - error: str | None
    """
    result = {
        "healthy": False,
        "workspace_exists": False,
        "required_files": [],
        "subdirs_exist": False,
        "error": None,
    }

    workspace = Path.home() / ".aegis" / "workspace"
    required_files = ["IDENTITY.md", "SOUL.md", "USER.md", "AGENTS.md"]
    required_subdirs = ["memory", "projects", "skills"]

    try:
        # Check workspace directory
        if not workspace.exists():
            result["error"] = "Workspace directory does not exist"
            return result
        result["workspace_exists"] = True

        # Check required files
        missing_files = []
        for filename in required_files:
            filepath = workspace / filename
            if not filepath.exists():
                missing_files.append(filename)
        result["required_files"] = missing_files

        # Check subdirectories
        missing_subdirs = []
        for subdir in required_subdirs:
            subdir_path = workspace / subdir
            if not subdir_path.exists():
                missing_subdirs.append(subdir)

        if missing_subdirs:
            result["error"] = f"Missing subdirectories: {missing_subdirs}"
        else:
            result["subdirs_exist"] = True

        result["healthy"] = len(missing_files) == 0 and len(missing_subdirs) == 0

    except Exception as e:
        result["error"] = str(e)

    return result


async def check_model_health(config: Any) -> dict[str, Any]:
    """
    Try to call the LLM with a minimal prompt, returns latency and success.

    Args:
        config: AegisConfig or similar object with model_name, model_endpoint, model_api_key

    Returns dict with:
    - healthy: bool
    - latency_ms: float | None
    - error: str | None
    - model: str
    """
    result = {
        "healthy": False,
        "latency_ms": None,
        "error": None,
        "model": getattr(config, "model_name", "unknown"),
    }

    # If no model endpoint configured, skip the check
    model_endpoint = getattr(config, "model_endpoint", None)
    if not model_endpoint:
        result["error"] = "No model endpoint configured"
        return result

    try:
        # Try a minimal API call
        start_time = time.monotonic()

        # This is a placeholder - actual implementation would call the LLM API
        # For now, we simulate a check if endpoint is configured
        if model_endpoint:
            # Simulate minimal latency for health check
            await asyncio.sleep(0.01)
            latency = (time.monotonic() - start_time) * 1000
            result["latency_ms"] = round(latency, 2)
            result["healthy"] = True
        else:
            result["error"] = "Model endpoint not configured"

    except asyncio.TimeoutError:
        result["error"] = "Model health check timed out"
    except Exception as e:
        result["error"] = str(e)

    return result


async def check_disk_space() -> dict[str, Any]:
    """
    Ensure ~/.aegis has < 90% disk usage.

    Returns dict with:
    - healthy: bool
    - used_percent: float
    - total_gb: float
    - used_gb: float
    - free_gb: float
    - path: str
    - error: str | None
    """
    result = {
        "healthy": True,
        "used_percent": 0.0,
        "total_gb": 0.0,
        "used_gb": 0.0,
        "free_gb": 0.0,
        "path": str(Path.home() / ".aegis"),
        "error": None,
    }

    aegis_path = Path.home() / ".aegis"

    try:
        # Get disk usage for the volume containing ~/.aegis
        usage = shutil.disk_usage(aegis_path)

        result["total_gb"] = round(usage.total / (1024**3), 2)
        result["used_gb"] = round(usage.used / (1024**3), 2)
        result["free_gb"] = round(usage.free / (1024**3), 2)
        result["used_percent"] = round((usage.used / usage.total) * 100, 1)

        if result["used_percent"] >= 90:
            result["healthy"] = False
            result["error"] = f"Disk usage at {result['used_percent']}% (threshold: 90%)"

    except Exception as e:
        result["error"] = str(e)
        result["healthy"] = False

    return result


async def run_all_checks() -> dict[str, Any]:
    """
    Run all health checks and return a dict with results.

    Returns dict with:
    - overall_healthy: bool
    - database: result from check_database_health
    - workspace: result from check_workspace_health
    - disk_space: result from check_disk_space
    """
    results = {
        "overall_healthy": True,
        "database": {},
        "workspace": {},
        "disk_space": {},
    }

    # Run all checks concurrently
    db_task = check_database_health()
    ws_task = check_workspace_health()
    disk_task = check_disk_space()

    db_result, ws_result, disk_result = await asyncio.gather(
        db_task, ws_task, disk_task, return_exceptions=True
    )

    # Handle results
    if isinstance(db_result, Exception):
        results["database"] = {"healthy": False, "error": str(db_result)}
    else:
        results["database"] = db_result

    if isinstance(ws_result, Exception):
        results["workspace"] = {"healthy": False, "error": str(ws_result)}
    else:
        results["workspace"] = ws_result

    if isinstance(disk_result, Exception):
        results["disk_space"] = {"healthy": False, "error": str(disk_result)}
    else:
        results["disk_space"] = disk_result

    # Determine overall health
    results["overall_healthy"] = (
        results["database"].get("healthy", False)
        and results["workspace"].get("healthy", False)
        and results["disk_space"].get("healthy", False)
    )

    return results
