"""
SQLite Database Layer.

All agent state lives here: sessions, messages, memory, skills, audit log.
"""

from __future__ import annotations

import aiosqlite
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Sequence

log = logging.getLogger(__name__)


@dataclass
class Session:
    id: str
    channel: str
    user_id: str
    created_at: int  # Unix timestamp ms
    updated_at: int
    model: str
    system_prompt: str | None = None
    metadata: dict | None = None
    title: str | None = None


@dataclass
class Message:
    id: str
    session_id: str
    role: str  # 'user' | 'assistant' | 'tool'
    content: str
    tool_name: str | None = None
    created_at: int = 0
    token_count: int = 0


@dataclass
class MemoryEntry:
    key: str
    value: str
    updated_at: int
    source: str  # 'user' | 'agent' | 'refine'
    tags: list[str] | None = None


@dataclass
class Skill:
    id: str
    name: str
    description: str | None
    triggers: list[str]
    created_at: int
    last_used_at: int | None
    source: str  # 'built_in' | 'user_created' | 'installed'


@dataclass
class AuditEntry:
    id: int
    session_id: str | None
    timestamp: int
    level: str  # 'green' | 'yellow' | 'red'
    command: str
    pattern_matched: str | None
    action: str  # 'executed' | 'blocked' | 'logged'
    result: str | None
    user_override: bool


class Database:
    SCHEMA = """
    CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY,
        channel TEXT NOT NULL,
        user_id TEXT NOT NULL,
        created_at INTEGER NOT NULL,
        updated_at INTEGER NOT NULL,
        model TEXT NOT NULL,
        system_prompt TEXT,
        metadata JSON
    );

    CREATE TABLE IF NOT EXISTS messages (
        id TEXT PRIMARY KEY,
        session_id TEXT NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        tool_name TEXT,
        created_at INTEGER NOT NULL,
        token_count INTEGER DEFAULT 0,
        FOREIGN KEY (session_id) REFERENCES sessions(id)
    );

    CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);
    CREATE INDEX IF NOT EXISTS idx_messages_created ON messages(created_at);

    CREATE TABLE IF NOT EXISTS memory (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        updated_at INTEGER NOT NULL,
        source TEXT NOT NULL,
        tags JSON
    );

    CREATE TABLE IF NOT EXISTS memory_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        key TEXT NOT NULL,
        action TEXT NOT NULL,
        value_preview TEXT,
        timestamp INTEGER NOT NULL,
        session_id TEXT REFERENCES sessions(id)
    );

    CREATE TABLE IF NOT EXISTS skills (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        description TEXT,
        triggers JSON NOT NULL,
        created_at INTEGER NOT NULL,
        last_used_at INTEGER,
        source TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS skill_files (
        skill_id TEXT NOT NULL REFERENCES skills(id),
        path TEXT NOT NULL,
        content TEXT NOT NULL,
        file_order INTEGER NOT NULL
    );

    CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT REFERENCES sessions(id),
        timestamp INTEGER NOT NULL,
        level TEXT NOT NULL,
        command TEXT NOT NULL,
        pattern_matched TEXT,
        action TEXT NOT NULL,
        result TEXT,
        user_override INTEGER DEFAULT 0
    );

    CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp);
    CREATE INDEX IF NOT EXISTS idx_audit_level ON audit_log(level);

    CREATE TABLE IF NOT EXISTS heartbeat_state (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        updated_at INTEGER NOT NULL
    );

    CREATE TABLE IF NOT EXISTS goals (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        goal_text TEXT NOT NULL,
        criteria JSON NOT NULL,
        status TEXT NOT NULL,
        current_version TEXT NOT NULL,
        subagent_count INTEGER DEFAULT 0,
        total_tokens INTEGER DEFAULT 0,
        created_at INTEGER NOT NULL,
        updated_at INTEGER NOT NULL,
        completed_at INTEGER
    );

    CREATE INDEX IF NOT EXISTS idx_goals_status ON goals(status);

    CREATE TABLE IF NOT EXISTS goal_versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        goal_id TEXT NOT NULL REFERENCES goals(id),
        version TEXT NOT NULL,
        specs_path TEXT NOT NULL,
        code_path TEXT NOT NULL,
        tests_path TEXT NOT NULL,
        criteria_results JSON,
        subagent_runs INTEGER DEFAULT 0,
        notes TEXT,
        created_at INTEGER NOT NULL
    );

    CREATE INDEX IF NOT EXISTS idx_goal_versions_goal ON goal_versions(goal_id);

    CREATE TABLE IF NOT EXISTS goal_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        goal_id TEXT NOT NULL REFERENCES goals(id),
        event_type TEXT NOT NULL,
        details JSON,
        created_at INTEGER NOT NULL
    );

    CREATE INDEX IF NOT EXISTS idx_goal_events_goal ON goal_events(goal_id);

    CREATE TABLE IF NOT EXISTS goal_checkpoints (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        goal_id TEXT NOT NULL REFERENCES goals(id),
        version TEXT NOT NULL,
        checkpoint_name TEXT NOT NULL,
        state_json JSON NOT NULL,
        created_at INTEGER NOT NULL
    );

    CREATE INDEX IF NOT EXISTS idx_goal_checkpoints_goal ON goal_checkpoints(goal_id);

    """

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or (Path.home() / ".aegis" / "aegis.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: aiosqlite.Connection | None = None

    async def initialize(self) -> None:
        self._conn = await aiosqlite.connect(str(self.db_path))
        await self._conn.execute("PRAGMA journal_mode=WAL")
        await self._conn.execute("PRAGMA foreign_keys=ON")
        await self._conn.executescript(self.SCHEMA)
        await self._conn.commit()
        log.info("database initialized", path=str(self.db_path))

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if not self._conn:
            raise RuntimeError("Database not initialized")
        return self._conn

    # ─── Sessions ──────────────────────────────────────────────────────────────

    async def create_session(
        self,
        session_id: str,
        channel: str,
        user_id: str,
        model: str,
        title: str | None = None,
        system_prompt: str | None = None,
        metadata: dict | None = None,
    ) -> Session:
        now = self._now_ms()
        session_metadata = dict(metadata or {})
        if title is not None:
            session_metadata["title"] = title
        await self.conn.execute(
            """INSERT INTO sessions (id, channel, user_id, created_at, updated_at, model, system_prompt, metadata)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id,
                channel,
                user_id,
                now,
                now,
                model,
                system_prompt,
                json.dumps(session_metadata) if session_metadata else None,
            ),
        )
        await self.conn.commit()
        return Session(
            id=session_id,
            channel=channel,
            user_id=user_id,
            created_at=now,
            updated_at=now,
            model=model,
            system_prompt=system_prompt,
            metadata=session_metadata or None,
            title=title,
        )

    async def get_session(self, session_id: str) -> Session | None:
        cursor = await self.conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
        row = await cursor.fetchone()
        if not row:
            return None
        return self._row_to_session(row)

    async def list_sessions(self, limit: int = 50, offset: int = 0) -> Sequence[Session]:
        rows = await self.conn.execute_fetchall(
            "SELECT * FROM sessions ORDER BY updated_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        )
        return [self._row_to_session(r) for r in rows]

    async def update_session(self, session_id: str) -> None:
        await self.conn.execute(
            "UPDATE sessions SET updated_at = ? WHERE id = ?",
            (self._now_ms(), session_id),
        )
        await self.conn.commit()

    async def delete_session(self, session_id: str) -> None:
        await self.conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        await self.conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        await self.conn.commit()

    # ─── Messages ─────────────────────────────────────────────────────────────

    async def add_message(
        self,
        message_id: str,
        session_id: str,
        role: str,
        content: str,
        tool_name: str | None = None,
    ) -> Message:
        now = self._now_ms()
        await self.conn.execute(
            """INSERT INTO messages (id, session_id, role, content, tool_name, created_at, token_count)
               VALUES (?, ?, ?, ?, ?, ?, 0)""",
            (message_id, session_id, role, content, tool_name, now),
        )
        await self.conn.execute(
            "UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id)
        )
        await self.conn.commit()
        return Message(
            id=message_id,
            session_id=session_id,
            role=role,
            content=content,
            tool_name=tool_name,
            created_at=now,
            token_count=0,
        )

    async def get_messages(self, session_id: str, limit: int = 100) -> Sequence[Message]:
        rows = await self.conn.execute_fetchall(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY created_at ASC LIMIT ?",
            (session_id, limit),
        )
        return [self._row_to_message(r) for r in rows]

    async def session_message_update_token_count(
        self, message_id: str, token_count: int,
    ) -> None:
        """Update the token count for a message."""
        await self.conn.execute(
            "UPDATE messages SET token_count = ? WHERE id = ?",
            (token_count, message_id),
        )
        await self.conn.commit()

    # ─── Memory ──────────────────────────────────────────────────────────────

    async def memory_read(self, key: str) -> MemoryEntry | None:
        cursor = await self.conn.execute("SELECT * FROM memory WHERE key = ?", (key,))
        row = await cursor.fetchone()
        if not row:
            return None
        return self._row_to_memory(row)

    async def memory_write(
        self,
        key: str,
        value: str,
        source: str = "agent",
        tags: list[str] | None = None,
    ) -> MemoryEntry:
        now = self._now_ms()
        await self.conn.execute(
            """INSERT INTO memory (key, value, updated_at, source, tags)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(key) DO UPDATE SET value = excluded.value,
                                              updated_at = excluded.updated_at,
                                              source = excluded.source,
                                              tags = excluded.tags""",
            (key, value, now, source, json.dumps(tags) if tags else None),
        )
        await self.conn.commit()
        return MemoryEntry(key=key, value=value, updated_at=now, source=source, tags=tags)

    async def memory_delete(self, key: str) -> bool:
        cursor = await self.conn.execute("DELETE FROM memory WHERE key = ?", (key,))
        await self.conn.commit()
        return cursor.rowcount > 0

    async def memory_search(self, query: str, limit: int = 20) -> Sequence[MemoryEntry]:
        rows = await self.conn.execute_fetchall(
            """SELECT * FROM memory
               WHERE value LIKE ? OR key LIKE ?
               ORDER BY updated_at DESC LIMIT ?""",
            (f"%{query}%", f"%{query}%", limit),
        )
        return [self._row_to_memory(r) for r in rows]

    async def memory_all(self) -> Sequence[MemoryEntry]:
        rows = await self.conn.execute_fetchall(
            "SELECT * FROM memory ORDER BY updated_at DESC"
        )
        return [self._row_to_memory(r) for r in rows]

    async def memory_log_event(
        self, key: str, action: str, session_id: str | None = None
    ) -> None:
        now = self._now_ms()
        preview = (await self.memory_read(key)).value[:200] if action != "delete" else None
        await self.conn.execute(
            "INSERT INTO memory_events (key, action, value_preview, timestamp, session_id) VALUES (?, ?, ?, ?, ?)",
            (key, action, preview, now, session_id),
        )
        await self.conn.commit()

    # ─── Skills ───────────────────────────────────────────────────────────────

    async def skill_list(self) -> Sequence[Skill]:
        rows = await self.conn.execute_fetchall(
            "SELECT * FROM skills ORDER BY last_used_at DESC NULLS LAST"
        )
        return [self._row_to_skill(r) for r in rows]

    async def skill_get(self, skill_id: str) -> Skill | None:
        cursor = await self.conn.execute("SELECT * FROM skills WHERE id = ?", (skill_id,))
        row = await cursor.fetchone()
        if not row:
            return None
        return self._row_to_skill(row)

    async def skill_create(
        self,
        skill_id: str,
        name: str,
        description: str | None,
        triggers: list[str],
        source: str = "user_created",
    ) -> Skill:
        now = self._now_ms()
        await self.conn.execute(
            """INSERT INTO skills (id, name, description, triggers, created_at, last_used_at, source)
               VALUES (?, ?, ?, ?, ?, NULL, ?)""",
            (skill_id, name, description, json.dumps(triggers), now, source),
        )
        await self.conn.commit()
        return Skill(
            id=skill_id,
            name=name,
            description=description,
            triggers=triggers,
            created_at=now,
            last_used_at=None,
            source=source,
        )

    async def skill_update_used(self, skill_id: str) -> None:
        await self.conn.execute(
            "UPDATE skills SET last_used_at = ? WHERE id = ?",
            (self._now_ms(), skill_id),
        )
        await self.conn.commit()

    async def skill_delete(self, skill_id: str) -> bool:
        cursor = await self.conn.execute("DELETE FROM skills WHERE id = ?", (skill_id,))
        await self.conn.commit()
        return cursor.rowcount > 0

    async def skill_get_files(self, skill_id: str) -> list[dict]:
        rows = await self.conn.execute_fetchall(
            "SELECT * FROM skill_files WHERE skill_id = ? ORDER BY file_order",
            (skill_id,),
        )
        return [
            {"path": r[1], "content": r[2], "file_order": r[3]}
            for r in rows
        ]

    async def skill_save_files(self, skill_id: str, files: list[dict]) -> None:
        for i, f in enumerate(files):
            await self.conn.execute(
                """INSERT INTO skill_files (skill_id, path, content, file_order)
                   VALUES (?, ?, ?, ?)""",
                (skill_id, f["path"], f["content"], i),
            )
        await self.conn.commit()

    # ─── Audit ────────────────────────────────────────────────────────────────

    async def audit_log(
        self,
        level: str,
        command: str,
        action: str,
        session_id: str | None = None,
        pattern_matched: str | None = None,
        result: str | None = None,
        user_override: bool = False,
    ) -> int:
        now = self._now_ms()
        cursor = await self.conn.execute(
            """INSERT INTO audit_log (session_id, timestamp, level, command, pattern_matched, action, result, user_override)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (session_id, now, level, command, pattern_matched, action, result, int(user_override)),
        )
        await self.conn.commit()
        return cursor.lastrowid or 0

    async def audit_recent(
        self, limit: int = 50, level: str | None = None
    ) -> Sequence[AuditEntry]:
        if level:
            rows = await self.conn.execute_fetchall(
                "SELECT * FROM audit_log WHERE level = ? ORDER BY timestamp DESC LIMIT ?",
                (level, limit),
            )
        else:
            rows = await self.conn.execute_fetchall(
                "SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            )
        return [self._row_to_audit(r) for r in rows]

    async def audit_summary(self, days: int = 7) -> dict:
        now = self._now_ms()
        cutoff = now - days * 86400 * 1000
        rows = await self.conn.execute_fetchall(
            """SELECT level, COUNT(*) as count FROM audit_log
               WHERE timestamp > ? GROUP BY level""",
            (cutoff,),
        )
        counts = {r[0]: r[1] for r in rows}
        return {
            "period_days": days,
            "green": counts.get("green", 0),
            "yellow": counts.get("yellow", 0),
            "red": counts.get("red", 0),
        }

    # ─── Heartbeat State ─────────────────────────────────────────────────────

    async def heartbeat_get(self, key: str) -> str | None:
        cursor = await self.conn.execute(
            "SELECT value FROM heartbeat_state WHERE key = ?", (key,)
        )
        row = await cursor.fetchone()
        return row[0] if row else None

    async def heartbeat_set(self, key: str, value: str) -> None:
        now = self._now_ms()
        await self.conn.execute(
            """INSERT INTO heartbeat_state (key, value, updated_at)
               VALUES (?, ?, ?)
               ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at""",
            (key, value, now),
        )
        await self.conn.commit()

    # ─── Helpers ─────────────────────────────────────────────────────────────

    @staticmethod
    def _now_ms() -> int:
        return int(datetime.now(timezone.utc).timestamp() * 1000)


    # ─── Goals ──────────────────────────────────────────────────────────────

    async def goal_create(
        self,
        goal_id: str,
        title: str,
        goal_text: str,
        criteria: list[str],
    ) -> Goal:
        now = self._now_ms()
        await self.conn.execute(
            """INSERT INTO goals (id, title, goal_text, criteria, status, current_version,
                                  subagent_count, total_tokens, created_at, updated_at)
               VALUES (?, ?, ?, ?, 'active', 'v0001', 0, 0, ?, ?)""",
            (goal_id, title, goal_text, json.dumps(criteria), now, now),
        )
        await self.conn.commit()
        return Goal(
            id=goal_id, title=title, goal_text=goal_text, criteria=criteria,
            status='active', current_version='v0001', subagent_count=0,
            total_tokens=0, created_at=now, updated_at=now, completed_at=None,
        )

    async def goal_get(self, goal_id: str) -> Goal | None:
        row = await self.conn.execute_select(
            "SELECT * FROM goals WHERE id = ?", (goal_id,)
        ) if hasattr(self.conn, 'execute_select') else None
        # Use regular execute + fetchone
        cursor = await self.conn.execute("SELECT * FROM goals WHERE id = ?", (goal_id,))
        row = await cursor.fetchone()
        if not row:
            return None
        return Goal(
            id=row[0], title=row[1], goal_text=row[2],
            criteria=json.loads(row[3]), status=row[4],
            current_version=row[5], subagent_count=row[6] or 0,
            total_tokens=row[7] or 0, created_at=row[8], updated_at=row[9],
            completed_at=row[10],
        )

    async def goal_list(self, status: str | None = None) -> list[Goal]:
        if status:
            cursor = await self.conn.execute(
                "SELECT * FROM goals WHERE status = ? ORDER BY created_at DESC", (status,)
            )
        else:
            cursor = await self.conn.execute("SELECT * FROM goals ORDER BY created_at DESC")
        rows = await cursor.fetchall()
        return [
            Goal(
                id=r[0], title=r[1], goal_text=r[2], criteria=json.loads(r[3]),
                status=r[4], current_version=r[5], subagent_count=r[6] or 0,
                total_tokens=r[7] or 0, created_at=r[8], updated_at=r[9],
                completed_at=r[10],
            ) for r in rows
        ]

    async def goal_update_status(self, goal_id: str, status: str) -> None:
        now = self._now_ms()
        completed_at = now if status in ('completed', 'failed', 'stopped') else None
        await self.conn.execute(
            """UPDATE goals SET status = ?, updated_at = ?, completed_at = ?
               WHERE id = ?""",
            (status, now, completed_at, goal_id),
        )
        await self.conn.commit()

    async def goal_increment_subagent(self, goal_id: str) -> None:
        await self.conn.execute(
            "UPDATE goals SET subagent_count = subagent_count + 1, updated_at = ? WHERE id = ?",
            (self._now_ms(), goal_id),
        )
        await self.conn.commit()

    async def goal_add_tokens(self, goal_id: str, tokens: int) -> None:
        await self.conn.execute(
            "UPDATE goals SET total_tokens = total_tokens + ?, updated_at = ? WHERE id = ?",
            (tokens, self._now_ms(), goal_id),
        )
        await self.conn.commit()

    async def goal_version_create(
        self, goal_id: str, version: str, specs_path: str,
        code_path: str, tests_path: str, notes: str | None = None,
    ) -> GoalVersion:
        now = self._now_ms()
        cursor = await self.conn.execute(
            """INSERT INTO goal_versions
               (goal_id, version, specs_path, code_path, tests_path, notes, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (goal_id, version, specs_path, code_path, tests_path, notes, now),
        )
        await self.conn.commit()
        vid = cursor.lastrowid
        # Update goal's current_version
        await self.conn.execute(
            "UPDATE goals SET current_version = ?, updated_at = ? WHERE id = ?",
            (version, now, goal_id),
        )
        await self.conn.commit()
        return GoalVersion(
            id=vid, goal_id=goal_id, version=version,
            specs_path=specs_path, code_path=code_path, tests_path=tests_path,
            criteria_results=None, subagent_runs=0, notes=notes, created_at=now,
        )

    async def goal_version_get(self, goal_id: str, version: str) -> GoalVersion | None:
        cursor = await self.conn.execute(
            "SELECT * FROM goal_versions WHERE goal_id = ? AND version = ?",
            (goal_id, version),
        )
        row = await cursor.fetchone()
        if not row:
            return None
        return GoalVersion(
            id=row[0], goal_id=row[1], version=row[2],
            specs_path=row[3], code_path=row[4], tests_path=row[5],
            criteria_results=json.loads(row[6]) if row[6] else None,
            subagent_runs=row[7] or 0, notes=row[8], created_at=row[9],
        )

    async def goal_bump_version(
        self, goal_id: str, spec_path: str, code_path: str, test_path: str,
    ) -> GoalVersion:
        """Create a new version for a goal, auto-incrementing the version number."""
        goal = await self.goal_get(goal_id)
        if not goal:
            raise ValueError(f"Goal {goal_id} not found")
        # Parse current version and bump
        current = goal.current_version  # e.g., "v0001"
        prefix = current[:1] if current.startswith('v') else 'v'
        num = int(current[len(prefix):]) if len(current) > len(prefix) else 0
        new_version = f"{prefix}{num + 1:04d}"
        return await self.goal_version_create(
            goal_id, new_version, spec_path, code_path, test_path,
        )

    async def goal_checkpoint_save(
        self, goal_id: str, version: str, checkpoint_name: str, state: dict,
    ) -> GoalCheckpoint:
        """Save a checkpoint for a goal at a specific version."""
        now = self._now_ms()
        cursor = await self.conn.execute(
            """INSERT INTO goal_checkpoints
               (goal_id, version, checkpoint_name, state_json, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (goal_id, version, checkpoint_name, json.dumps(state), now),
        )
        await self.conn.commit()
        checkpoint_id = cursor.lastrowid
        return GoalCheckpoint(
            id=checkpoint_id, goal_id=goal_id, version=version,
            checkpoint_name=checkpoint_name, state_json=state, created_at=now,
        )

    async def goal_checkpoint_restore(self, checkpoint_id: int) -> dict:
        """Restore state from a goal checkpoint."""
        cursor = await self.conn.execute(
            "SELECT state_json FROM goal_checkpoints WHERE id = ?",
            (checkpoint_id,),
        )
        row = await cursor.fetchone()
        if not row:
            raise ValueError(f"Checkpoint {checkpoint_id} not found")
        return json.loads(row[0])

    async def goal_checkpoints_list(self, goal_id: str, limit: int = 10) -> list[GoalCheckpoint]:
        """List recent checkpoints for a goal, newest first."""
        cursor = await self.conn.execute(
            """SELECT * FROM goal_checkpoints
               WHERE goal_id = ?
               ORDER BY created_at DESC, id DESC
               LIMIT ?""",
            (goal_id, limit),
        )
        rows = await cursor.fetchall()
        return [
            GoalCheckpoint(
                id=row[0],
                goal_id=row[1],
                version=row[2],
                checkpoint_name=row[3],
                state_json=json.loads(row[4]) if row[4] else {},
                created_at=row[5],
            )
            for row in rows
        ]

    async def goal_event_log(
        self, goal_id: str, event_type: str, details: dict | None = None,
    ) -> None:
        await self.conn.execute(
            "INSERT INTO goal_events (goal_id, event_type, details, created_at) VALUES (?, ?, ?, ?)",
            (goal_id, event_type, json.dumps(details) if details else None, self._now_ms()),
        )
        await self.conn.commit()

    async def goal_events_list(self, goal_id: str) -> list[GoalEvent]:
        cursor = await self.conn.execute(
            "SELECT * FROM goal_events WHERE goal_id = ? ORDER BY created_at ASC",
            (goal_id,)
        )
        rows = await cursor.fetchall()
        return [
            GoalEvent(
                id=r[0], goal_id=r[1], event_type=r[2],
                details=json.loads(r[3]) if r[3] else None, created_at=r[4],
            ) for r in rows
        ]


    @staticmethod
    def _row_to_session(row: tuple) -> Session:
        metadata = json.loads(row[7]) if row[7] else None
        return Session(
            id=row[0], channel=row[1], user_id=row[2],
            created_at=row[3], updated_at=row[4], model=row[5],
            system_prompt=row[6],
            metadata=metadata,
            title=metadata.get("title") if metadata else None,
        )

    @staticmethod
    def _row_to_message(row: tuple) -> Message:
        return Message(
            id=row[0], session_id=row[1], role=row[2],
            content=row[3], tool_name=row[4], created_at=row[5],
            token_count=row[6] if len(row) > 6 else 0,
        )

    @staticmethod
    def _row_to_memory(row: tuple) -> MemoryEntry:
        return MemoryEntry(
            key=row[0], value=row[1], updated_at=row[2],
            source=row[3], tags=json.loads(row[4]) if row[4] else None,
        )

    @staticmethod
    def _row_to_skill(row: tuple) -> Skill:
        return Skill(
            id=row[0], name=row[1], description=row[2],
            triggers=json.loads(row[3]), created_at=row[4],
            last_used_at=row[5], source=row[6],
        )

    @staticmethod
    def _row_to_audit(row: tuple) -> AuditEntry:
        return AuditEntry(
            id=row[0], session_id=row[1], timestamp=row[2],
            level=row[3], command=row[4], pattern_matched=row[5],
            action=row[6], result=row[7], user_override=bool(row[8]),
        )


@dataclass
class Goal:
    id: str
    title: str
    goal_text: str
    criteria: list[str]
    status: str  # 'active' | 'paused' | 'completed' | 'failed' | 'stopped'
    current_version: str
    subagent_count: int
    total_tokens: int
    created_at: int
    updated_at: int
    completed_at: int | None


@dataclass
class GoalVersion:
    id: int
    goal_id: str
    version: str
    specs_path: str
    code_path: str
    tests_path: str
    criteria_results: dict | None
    subagent_runs: int
    notes: str | None
    created_at: int


@dataclass
class GoalEvent:
    id: int
    goal_id: str
    event_type: str
    details: dict | None
    created_at: int


@dataclass
class GoalCheckpoint:
    id: int
    goal_id: str
    version: str
    checkpoint_name: str
    state_json: dict
    created_at: int
