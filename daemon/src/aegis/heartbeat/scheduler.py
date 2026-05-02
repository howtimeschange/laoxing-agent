"""
Heartbeat Scheduler — background ambient monitoring.

Runs periodic background tasks for system health, workspace maintenance,
and session management every 60 seconds.
"""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import structlog

from aegis.memory.db import Database
from aegis.workspace.bootstrap import Bootstrap, DEFAULT_WORKSPACE_TEMPLATE

log = structlog.get_logger()


@dataclass
class AegisConfig:
    """Minimal Aegis configuration for the heartbeat scheduler."""

    workspace_path: Path | None = None
    skills_path: Path | None = None
    model_name: str = "default"
    model_endpoint: str | None = None
    model_api_key: str | None = None

    @property
    def workspace(self) -> Path:
        return self.workspace_path or (Path.home() / ".aegis" / "workspace")

    @property
    def skills(self) -> Path:
        return self.skills_path or (self.workspace / "skills")


class HeartbeatScheduler:
    """
    Background scheduler for ambient monitoring.

    Runs periodic background tasks every 60 seconds:
    - Memory health check
    - Workspace files verification
    - Old session cleanup
    - Skills sync
    - Heartbeat logging
    """

    def __init__(
        self,
        db: Database,
        agent: Any = None,
        config: AegisConfig | None = None,
    ):
        self.db = db
        self.agent = agent
        self.config = config or AegisConfig()
        self.workspace_path = self.config.workspace
        self.skills_path = self.config.skills

        self._task: asyncio.Task | None = None
        self._running = False

    def start(self) -> None:
        """Start the scheduler loop as an asyncio task."""
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._run())
        log.info("heartbeat_scheduler_started", interval_seconds=60)

    async def stop(self) -> None:
        """Stop the scheduler and cancel the task."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        log.info("heartbeat_scheduler_stopped")

    async def _run(self) -> None:
        """Main scheduler loop."""
        while self._running:
            try:
                await asyncio.sleep(60)
                await self._run_tick()
            except asyncio.CancelledError:
                break
            except Exception as e:
                log.error("heartbeat_tick_error", error=str(e))

    async def _run_tick(self) -> None:
        """Run all registered heartbeat tasks."""
        log.debug("heartbeat_tick_start")

        await self._check_memory_health()
        await self._check_workspace_files()
        await self._cleanup_old_sessions()
        await self._sync_skills()
        await self._log_heartbeat()

        log.debug("heartbeat_tick_complete")

    async def _check_memory_health(self) -> None:
        """Check memory health and log warnings if issues found."""
        try:
            # Check memory entries count
            all_memory = await self.db.memory_all()
            memory_count = len(all_memory)

            # Check for stale memory entries (not updated in 30 days)
            now_ms = self.db._now_ms()
            stale_threshold = 30 * 86400 * 1000  # 30 days in ms
            stale_entries = [
                m for m in all_memory
                if (now_ms - m.updated_at) > stale_threshold
            ]

            if stale_entries:
                log.warning(
                    "heartbeat_memory_stale_entries",
                    count=len(stale_entries),
                    total=memory_count,
                )

            if memory_count > 10000:
                log.warning(
                    "heartbeat_memory_high_count",
                    count=memory_count,
                )

            log.debug(
                "heartbeat_memory_check",
                total=memory_count,
                stale=len(stale_entries),
            )
        except Exception as e:
            log.error("heartbeat_memory_health_error", error=str(e))

    async def _check_workspace_files(self) -> None:
        """Ensure workspace files exist, recreate from skeleton if missing."""
        try:
            workspace = self.workspace_path
            workspace.mkdir(parents=True, exist_ok=True)

            required_files = ["IDENTITY.md", "SOUL.md", "USER.md", "AGENTS.md"]
            missing_files = []

            for filename in required_files:
                filepath = workspace / filename
                if not filepath.exists():
                    missing_files.append(filename)
                    # Recreate from skeleton if available
                    if filename in DEFAULT_WORKSPACE_TEMPLATE:
                        filepath.write_text(DEFAULT_WORKSPACE_TEMPLATE[filename])
                        log.info("heartbeat_recreated_file", file=filename)

            if missing_files:
                log.warning(
                    "heartbeat_missing_workspace_files",
                    files=missing_files,
                )

            # Ensure subdirectories exist
            for subdir in ["memory", "projects", "skills"]:
                subdir_path = workspace / subdir
                subdir_path.mkdir(exist_ok=True)

            log.debug("heartbeat_workspace_check", missing=len(missing_files))
        except Exception as e:
            log.error("heartbeat_workspace_check_error", error=str(e))

    async def _cleanup_old_sessions(self) -> None:
        """Mark sessions older than 7 days as archived."""
        try:
            now_ms = self.db._now_ms()
            cutoff_ms = now_ms - (7 * 86400 * 1000)  # 7 days in ms

            # Get old sessions that aren't already archived
            sessions = await self.db.list_sessions(limit=1000)
            old_sessions = [
                s for s in sessions
                if s.updated_at < cutoff_ms
            ]

            archived_count = 0
            for session in old_sessions:
                # Archive the session by updating metadata
                # We don't delete, just mark as archived
                await self.db.conn.execute(
                    """UPDATE sessions SET metadata = json_set(COALESCE(metadata, '{}'), '$.archived', 1)
                       WHERE id = ?""",
                    (session.id,),
                )
                archived_count += 1

            if archived_count > 0:
                await self.db.conn.commit()
                log.info("heartbeat_archived_old_sessions", count=archived_count)

            log.debug("heartbeat_session_cleanup", processed=len(old_sessions))
        except Exception as e:
            log.error("heartbeat_session_cleanup_error", error=str(e))

    async def _sync_skills(self) -> None:
        """Rescan skills directory for new/removed skills."""
        try:
            skills_dir = self.skills_path
            if not skills_dir.exists():
                return

            # Get current skills from DB
            db_skills = {s.id: s for s in await self.db.skill_list()}
            db_skill_ids = set(db_skills.keys())

            # Scan skills directory
            discovered_ids = set()
            for skill_dir in skills_dir.iterdir():
                if not skill_dir.is_dir():
                    continue

                skill_id = skill_dir.name
                discovered_ids.add(skill_id)

                # Check if skill is in DB
                if skill_id not in db_skill_ids:
                    # Discover new skill
                    skill_md = skill_dir / "skill.md"
                    description = ""
                    triggers = []
                    if skill_md.exists():
                        content = skill_md.read_text()
                        # Simple parsing - extract name and triggers
                        lines = content.split("\n")
                        name = skill_id.replace("-", " ").title()
                        for line in lines:
                            if line.startswith("## Triggers"):
                                # Extract trigger patterns
                                pass
                        # For now, create a basic entry
                    try:
                        await self.db.skill_create(
                            skill_id=skill_id,
                            name=skill_id.replace("-", " ").title(),
                            description=description or f"Auto-discovered skill: {skill_id}",
                            triggers=triggers,
                            source="installed",
                        )
                        log.info("heartbeat_skill_discovered", skill_id=skill_id)
                    except Exception as e:
                        log.error("heartbeat_skill_create_error", skill_id=skill_id, error=str(e))

            # Find removed skills (in DB but not on disk)
            removed_ids = db_skill_ids - discovered_ids - {"builtin", "user-created"}
            for skill_id in removed_ids:
                # Don't delete, just log - skills might be temporarily removed
                log.debug("heartbeat_skill_missing", skill_id=skill_id)

            log.debug("heartbeat_skills_sync", discovered=len(discovered_ids))
        except Exception as e:
            log.error("heartbeat_skills_sync_error", error=str(e))

    async def _log_heartbeat(self) -> None:
        """Update heartbeat_state table."""
        try:
            now = datetime.now(timezone.utc)
            now_ms = self.db._now_ms()

            # Increment cycle count
            cycle_count_str = await self.db.heartbeat_get("cycle_count")
            cycle_count = int(cycle_count_str or "0") + 1

            # Update heartbeat state
            await self.db.heartbeat_set("cycle_count", str(cycle_count))
            await self.db.heartbeat_set("last_cycle", now.isoformat())
            await self.db.heartbeat_set("last_cycle_ms", str(now_ms))

            # Write to file for user readability
            state_file = self.workspace_path / "heartbeat-state.json"
            state = {
                "last_cycle": now.isoformat(),
                "cycle_count": cycle_count,
                "pending_notifications": [],
            }
            state_file.write_text(json.dumps(state, indent=2))

            log.debug("heartbeat_logged", cycle=cycle_count)
        except Exception as e:
            log.error("heartbeat_log_error", error=str(e))
