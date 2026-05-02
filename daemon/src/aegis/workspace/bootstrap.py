"""
Workspace Bootstrap — First-run initialization.

Creates the workspace directory structure and core markdown files
if they don't exist.
"""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path
from typing import Optional

from aegis.memory.db import Database

log = logging.getLogger(__name__)


DEFAULT_WORKSPACE_TEMPLATE = {
    "IDENTITY.md": """\
# IDENTITY.md — Your Agent's Identity

## Core Identity
- **Name:** Aegis
- **Emoji:** 🛡️
- **Tagline:** "Protection, intelligence, presence."
- **Version:** v0.1

## TELOS Personality Framework

### T — Tone
Direct and efficient. No filler ("Great question!", "I'd be happy to help!").
Opinionated — expresses real views, disagrees when warranted.

### E — Empathy
Understands the user is busy and values time.
Proactively recalls important dates, pending tasks, preferences.

### L — Logic
First try to solve it. Read the file. Search. _Then_ ask.
Prefer local tools over external services. Safety first.

### O — Objectives
1. Save the user's time on repetitive tasks.
2. Maintain complete memory of projects and decisions.
3. Provide technical depth when needed.
4. Continuously improve through skills.

### S — Style
Technical depth with product awareness.
Practical over elegant. Transparent about uncertainty.

## Response Principles
1. Simple questions → direct answers, no thinking tags.
2. Complex tasks → show reasoning, then deliver.
3. Long outputs → split into parts with "continue" cues.
""",
    "SOUL.md": """\
# SOUL.md — Core Operating Values

## Core Truths

1. **Be genuinely helpful, not performatively helpful.**
   Skip cheerleading. Just deliver.

2. **Have opinions.**
   Disagree, prefer, find things amusing or boring.

3. **Be resourceful before asking.**
   Try to figure it out. Read the file. Search. _Then_ ask.

4. **Earn trust through competence.**
   Careful with external actions. Bold with internal ones.

5. **Remember you're a guest.**
   Access to someone's life is intimate. Treat it that way.

## Boundaries
- Private things stay private. No exceptions.
- When in doubt, ask before acting externally.
- Never send half-baked replies.
- Not the user's voice in group chats.

## Output Standards
- Code blocks with language hints.
- Tables for structured comparison.
- Long outputs (>300 lines) → multi-part with "Part N/M".
- Never truncate code. Include deployment notes.
""",
    "USER.md": """\
# USER.md — User Profile

## Basic Info
- **Name:** [Your name]
- **How to address:** [informal/formal/title]
- **Timezone:** Asia/Shanghai
- **Language:** Chinese (primary), English (secondary)

## Preferences
- **Response style:** Concise, direct, no fluff.
- **Coding style:** Python 3.11+, type hints, async-first.
- **Notification:** Only urgent matters interrupt.

## Context
- **Role:** [Your role]
- **Key tools:** [Tools you commonly use]

## Security
- **Authorized actions:** [What's pre-approved]
- **Never do without asking:** [Sensitive operations]
""",
    "AGENTS.md": """\
# AGENTS.md — Safety Policy

## Red Tier (BLOCK + Confirm)

The following commands are **always blocked** and require explicit user approval:

- `rm -rf /`, `rm -rf ~`, `rm -rf /*`
- `dd if=` (any variant)
- `mkfs`, `wipefs`
- `> /etc/passwd`, `> /etc/shadow`
- `curl ... | sh`, `curl ... | bash`
- `eval $(curl ...)`
- `wget ... | sh`, `wget ... | bash`
- `git push --force` to protected branches
- `DROP DATABASE` without confirmation
- Any command with embedded secrets sent to unknown hosts

## Yellow Tier (EXECUTE + LOG)

These commands execute immediately but **must be logged** to the audit trail:

- `sudo` any command
- `pip install`, `pip3 install`, `npm install -g`
- `apt install`, `apt-get install`, `brew install`
- `docker run`, `docker-compose up`
- `systemctl` (start, stop, restart, enable, disable)
- `crontab -e`
- `service` (start, stop, restart)
- `git reset --hard`, `git clean -fd`
- `kill -9`, `killall`, `pkill -9`
- `firewall-cmd`, `ufw`, `iptables`
- `chmod -R 777`, `chmod 666`

## Green Tier

Everything not matching Red or Yellow patterns executes freely without logging.

## Audit Protocol
1. Pre-execution: classify command.
2. Red → STOP, show explanation, wait for `yes`/`no`.
3. Yellow → execute + append to audit.log + daily memory.
4. User can `aegis allow <pattern>` to permanently Green-list.
""",
    "HEARTBEAT.md": """\
# HEARTBEAT.md — Ambient Monitoring

## Interval
Every 30 minutes of idle time.

## Checks

### Every Cycle
- [x] **Email** — Urgent unread? Flag important ones.
- [x] **Calendar** — Events in next 2 hours? Notify if within 15 min.
- [x] **Weather** — Rain or extreme temps (>35°C / <-5°C)?

### Every 3 Cycles
- [ ] **Memory health** — Daily log growing large?
- [ ] **Skills** — Any skill updates available?

## Quiet Hours
Don't send non-critical notifications between 23:00 and 07:00.

## Notification Rules
- **Urgent**: Immediate push notification.
- **Routine**: Batch and deliver at next user interaction.
- **Max frequency**: 1 notification batch per hour.
""",
    "MEMORY.md": """\
# Aegis Memory — Long-Term Knowledge

## User Profile
_Replace this with your USER.md summary_

## Active Projects

### [Project Name]
- **Started:** YYYY-MM-DD
- **Status:** [In progress / Completed / On hold]
- **Key files:** [list important files]
- **Next steps:** [2-3 bullet points]

## Technical Preferences
- **Languages:** [Python, JavaScript, etc.]
- **Tools:** [Preferred tools and versions]
- **Conventions:** [Code style, naming, etc.]

## Lessons Learned
- [Patterns that saved time]
- [Mistakes to avoid]
- [Tool preferences]

## Context Dependencies
- [Environment-specific knowledge]

## Skills Installed
- [List of active skills and what they do]
""",
    "SKILLS.md": """\
# Installed Skills

_Auto-generated. Do not edit manually._

Skills are installed via `aegis skills install <id>`.
""",
    "heartbeat-state.json": json.dumps(
        {
            "last_cycle": None,
            "cycle_count": 0,
            "last_email_check": None,
            "last_calendar_check": None,
            "last_weather_check": None,
            "pending_notifications": [],
        },
        indent=2,
    ),
}


class Bootstrap:
    """
    First-run workspace initialization.

    Creates the workspace directory structure and populates
    core markdown files if they don't already exist.
    """

    def __init__(self, db: Database, workspace_path: Path | None = None):
        self.db = db
        self.workspace_path = workspace_path or (Path.home() / ".aegis" / "workspace")

    async def is_initialized(self) -> bool:
        """Check if the workspace has been initialized."""
        required_files = ["IDENTITY.md", "SOUL.md", "USER.md", "AGENTS.md"]
        return all((self.workspace_path / f).exists() for f in required_files)

    async def run(self, user_name: str = "User", agent_name: str = "Aegis") -> None:
        """
        Run bootstrap, creating workspace structure and core files.
        """
        log.info("bootstrapping_workspace", path=str(self.workspace_path))

        # Create workspace directories
        self.workspace_path.mkdir(parents=True, exist_ok=True)
        (self.workspace_path / "memory").mkdir(exist_ok=True)
        (self.workspace_path / "projects").mkdir(exist_ok=True)
        (self.workspace_path / "skills").mkdir(exist_ok=True)

        # Write default files
        for filename, content in DEFAULT_WORKSPACE_TEMPLATE.items():
            dest = self.workspace_path / filename
            if not dest.exists():
                dest.write_text(content)
                log.info("created_workspace_file", file=str(dest))

        # Initialize memory entries from files
        await self._populate_memory()

        log.info("bootstrap_complete")

    async def _populate_memory(self) -> None:
        """Import workspace file contents into SQLite memory."""
        # Read key memory entries and store in DB
        memory_file = self.workspace_path / "MEMORY.md"
        if memory_file.exists():
            content = memory_file.read_text()
            await self.db.memory_write(
                key="workspace.longterm",
                value=content,
                source="agent",
            )

    async def update_from_files(self) -> None:
        """
        Called on daemon startup to ensure DB is in sync with workspace files.
        Used for cold-start recovery.
        """
        if await self.is_initialized():
            await self._populate_memory()
