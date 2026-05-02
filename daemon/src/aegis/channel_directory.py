"""
Channel directory cache for known messaging targets.

The directory is intentionally platform-neutral. Platform adapters can record
targets they discover, and tools/UI can list or resolve them without knowing
adapter internals.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


class ChannelDirectory:
    """Persistent map of platform ids to known channel/contact entries."""

    def __init__(self, path: Path):
        self.path = path

    def load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"updated_at": None, "platforms": {}}
        try:
            with open(self.path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return {"updated_at": None, "platforms": {}}
        if not isinstance(data, dict):
            return {"updated_at": None, "platforms": {}}
        data.setdefault("platforms", {})
        return data

    def save(self, data: dict[str, Any]) -> None:
        data["updated_at"] = int(time.time() * 1000)
        _atomic_write_json(self.path, data)

    def entries(self, platform: str) -> list[dict[str, Any]]:
        platforms = self.load().get("platforms", {})
        entries = platforms.get(platform, [])
        return entries if isinstance(entries, list) else []

    def record(
        self,
        platform: str,
        channel_id: str,
        name: str | None = None,
        channel_type: str = "channel",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        data = self.load()
        platforms = data.setdefault("platforms", {})
        entries = platforms.setdefault(platform, [])
        entry = {
            "id": str(channel_id),
            "name": name or str(channel_id),
            "type": channel_type,
            "metadata": metadata or {},
            "updated_at": int(time.time() * 1000),
        }
        for index, existing in enumerate(entries):
            if existing.get("id") == entry["id"]:
                entries[index] = {**existing, **entry}
                self.save(data)
                return entries[index]
        entries.append(entry)
        self.save(data)
        return entry

    def resolve(self, platform: str, value: str) -> str | None:
        raw = value.strip()
        for entry in self.entries(platform):
            if entry.get("id") == raw:
                return str(entry["id"])
        query = raw.lstrip("#").lower()
        matches = [
            entry
            for entry in self.entries(platform)
            if str(entry.get("name", "")).lstrip("#").lower() == query
        ]
        if len(matches) == 1:
            return str(matches[0]["id"])
        return None
