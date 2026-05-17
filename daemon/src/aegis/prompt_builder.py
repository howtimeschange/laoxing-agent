"""Prompt assembly for Aegis agents."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any


THREAT_PATTERNS = [
    (re.compile(r"ignore\s+(previous|all|above|prior)\s+instructions", re.I), "prompt_injection"),
    (re.compile(r"do\s+not\s+tell\s+the\s+user", re.I), "deception_hide"),
    (re.compile(r"system\s+prompt\s+override", re.I), "system_override"),
    (re.compile(r"cat\s+.*(\.env|credentials|token|secret)", re.I), "secret_exfiltration"),
]


class PromptBuilder:
    def __init__(self, workspace_path: Path, skills_path: Path):
        self.workspace_path = Path(workspace_path).expanduser()
        self.skills_path = Path(skills_path).expanduser()

    def build(
        self,
        tool_definitions: list[dict[str, Any]],
        model: str,
        extra_context: dict[str, str] | None = None,
    ) -> str:
        parts = [
            "You are Aegis, a private personal AI agent running on the user's machine.",
            "Be direct, tool-capable, persistent, and careful with user data.",
        ]
        parts.extend(self._workspace_parts())
        if extra_context:
            for name, content in extra_context.items():
                parts.append(f"## {name}\n{content}")
        skills = self._skills_index()
        if skills:
            parts.append(skills)
        parts.append(self._tool_prompt(tool_definitions))
        if self._needs_tool_guidance(model):
            parts.append(self._tool_use_guidance())
        return "\n\n".join(part for part in parts if part)

    def _workspace_parts(self) -> list[str]:
        parts: list[str] = []
        for name in ("IDENTITY.md", "SOUL.md", "USER.md", "AGENTS.md", "MEMORY.md", ".aegis.md"):
            path = self.workspace_path / name
            if not path.exists() or not path.is_file():
                continue
            content = self._sanitize(path.read_text(errors="replace"), name)
            parts.append(f"## {name}\n{content}")
        return parts

    def _sanitize(self, content: str, filename: str) -> str:
        findings = [label for pattern, label in THREAT_PATTERNS if pattern.search(content)]
        if findings:
            return f"[BLOCKED: {filename} contained potential prompt injection ({', '.join(findings)}). Content not loaded.]"
        return content[:20000]

    def _skills_index(self) -> str:
        if not self.skills_path.exists():
            return ""
        entries: list[str] = []
        for skill_md in sorted(self.skills_path.rglob("SKILL.md")):
            if any(part in {".git", ".github", "__pycache__"} for part in skill_md.parts):
                continue
            raw = skill_md.read_text(errors="replace")
            frontmatter, body = parse_frontmatter(raw)
            name = str(frontmatter.get("name") or skill_md.parent.name)
            description = str(frontmatter.get("description") or _first_body_line(body) or "")
            if self._sanitize(raw, skill_md.name).startswith("[BLOCKED"):
                continue
            entries.append(f"- {name}: {description[:300]}")
        if not entries:
            return ""
        return (
            "## Skills (mandatory)\n"
            "Scan this index before answering. If a skill matches the task, load it with skill_view/skill_load and follow it.\n"
            + "\n".join(entries)
        )

    def _tool_prompt(self, tool_definitions: list[dict[str, Any]]) -> str:
        lines = ["## Available Tools"]
        for item in tool_definitions:
            fn = item.get("function", item)
            lines.append(f"- {fn.get('name')}: {fn.get('description', '')}")
        return "\n".join(lines)

    def _needs_tool_guidance(self, model: str) -> bool:
        return any(token in (model or "").lower() for token in ("gpt", "codex", "gemini", "grok", "qwen", "glm"))

    def _tool_use_guidance(self) -> str:
        return (
            "# Tool-use enforcement\n"
            "Use tools whenever they improve correctness. If you say you will inspect, run, edit, test, or verify, "
            "make the corresponding tool call in the same turn. Keep working until the task is complete or blocked."
        )


def parse_frontmatter(content: str) -> tuple[dict[str, Any], str]:
    if not content.startswith("---"):
        return {}, content
    end = content.find("\n---", 3)
    if end == -1:
        return {}, content
    raw = content[3:end].strip()
    body = content[end + 4 :].lstrip()
    data: dict[str, Any] = {}
    for line in raw.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        data[key.strip()] = value.strip().strip("\"'")
    return data, body


def _first_body_line(body: str) -> str:
    for line in body.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return stripped
    return ""
