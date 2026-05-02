"""
Code-based pairing store for channel authorization.

The implementation is a compact Aegis version of Hermes Agent's pairing flow:
short-lived unambiguous codes, atomic JSON writes, pending requests, and
approved users per platform.
"""

from __future__ import annotations

import json
import os
import secrets
import tempfile
import time
from pathlib import Path
from typing import Any

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
CODE_TTL_SECONDS = 3600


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
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


class PairingStore:
    """Persistent pairing request and approval store."""

    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _pending_path(self, platform: str) -> Path:
        return self.root / f"{platform}-pending.json"

    def _approved_path(self, platform: str) -> Path:
        return self.root / f"{platform}-approved.json"

    def _load_json(self, path: Path) -> dict[str, Any]:
        if not path.exists():
            return {}
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def _save_json(self, path: Path, data: dict[str, Any]) -> None:
        _atomic_write_json(path, data)

    def _cleanup_expired(self, platform: str) -> None:
        pending = self._load_json(self._pending_path(platform))
        now = time.time()
        active = {
            code: item
            for code, item in pending.items()
            if now - float(item.get("created_at", 0)) <= CODE_TTL_SECONDS
        }
        if active != pending:
            self._save_json(self._pending_path(platform), active)

    def create_request(self, platform: str, user_id: str, user_name: str = "") -> dict[str, Any]:
        self._cleanup_expired(platform)
        pending = self._load_json(self._pending_path(platform))
        code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
        pending[code] = {
            "user_id": user_id,
            "user_name": user_name,
            "created_at": time.time(),
        }
        self._save_json(self._pending_path(platform), pending)
        return {
            "platform": platform,
            "code": code,
            "user_id": user_id,
            "user_name": user_name,
        }

    def approve(self, platform: str, code: str) -> dict[str, Any] | None:
        self._cleanup_expired(platform)
        normalized = code.upper().strip()
        pending = self._load_json(self._pending_path(platform))
        entry = pending.pop(normalized, None)
        if entry is None:
            return None
        self._save_json(self._pending_path(platform), pending)
        approved = self._load_json(self._approved_path(platform))
        approved[str(entry["user_id"])] = {
            "user_name": entry.get("user_name", ""),
            "approved_at": time.time(),
        }
        self._save_json(self._approved_path(platform), approved)
        return {
            "platform": platform,
            "user_id": str(entry["user_id"]),
            "user_name": entry.get("user_name", ""),
        }

    def pending(self, platform: str | None = None) -> list[dict[str, Any]]:
        platforms = [platform] if platform else self._platforms("pending")
        results: list[dict[str, Any]] = []
        for item_platform in platforms:
            self._cleanup_expired(item_platform)
            pending = self._load_json(self._pending_path(item_platform))
            for code, item in pending.items():
                results.append(
                    {
                        "platform": item_platform,
                        "code": code,
                        "user_id": str(item.get("user_id", "")),
                        "user_name": item.get("user_name", ""),
                        "created_at": int(float(item.get("created_at", 0)) * 1000),
                    }
                )
        return results

    def approved(self, platform: str | None = None) -> list[dict[str, Any]]:
        platforms = [platform] if platform else self._platforms("approved")
        results: list[dict[str, Any]] = []
        for item_platform in platforms:
            approved = self._load_json(self._approved_path(item_platform))
            for user_id, item in approved.items():
                results.append(
                    {
                        "platform": item_platform,
                        "user_id": user_id,
                        "user_name": item.get("user_name", ""),
                        "approved_at": int(float(item.get("approved_at", 0)) * 1000),
                    }
                )
        return results

    def _platforms(self, suffix: str) -> list[str]:
        platforms = []
        for path in self.root.glob(f"*-{suffix}.json"):
            platforms.append(path.name[: -len(f"-{suffix}.json")])
        return sorted(platforms)
