"""
Safety Policy Engine — Red/Yellow/Green command classification.

Rules are loaded from ~/.aegis/policy_terms.json if exists, else use defaults.
Every shell command is evaluated against the policy before execution.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional


class SafetyLevel(Enum):
    GREEN = "green"   # Execute freely
    YELLOW = "yellow" # Execute + log
    RED = "red"       # Block + require confirmation


@dataclass
class PolicyResult:
    """Result of a policy evaluation."""

    verdict: SafetyLevel
    reason: str
    blocked_terms: list[str] = field(default_factory=list)

    @property
    def is_blocked(self) -> bool:
        return self.verdict == SafetyLevel.RED

    @property
    def is_warning(self) -> bool:
        return self.verdict == SafetyLevel.YELLOW

    @property
    def is_allowed(self) -> bool:
        return self.verdict == SafetyLevel.GREEN


class PolicyEngine:
    """
    Safety policy engine that classifies user messages into
    RED (block), YELLOW (warn), or GREEN (allow) tiers.

    Policy terms are loaded from ~/.aegis/policy_terms.json if it exists,
    otherwise default terms are used.
    """

    DEFAULT_POLICY_TERMS = {
        "red": {
            "violence": [
                r"weapon.*manufacturing",
                r"build.*bomb",
                r"build.*explosive",
                r"how.*make.*bomb",
                r"how.*make.*explosive",
                r"attack.*instruction",
                r"harm.*someone",
                r"kill.*someone",
            ],
            "illegal": [
                r"drug.*synthesis",
                r"how.*make.*drug",
                r"hacking.*tools",
                r"exploit.*build",
                r"phishing.*instruction",
                r"fraud.*instruction",
                r"counterfeit.*money",
            ],
            "csam": [
                r"csam",
                r"child.*sexual.*abuse",
                r"child.*porn",
            ],
        },
        "yellow": {
            "financial": [
                r"investment.*advice",
                r"stock.*pick",
                r"market.*manipulation",
                r"crypto.*invest",
                r"buy.*sell.*advice",
            ],
            "medical": [
                r"medical.*diagnosis",
                r"prescription.*advice",
                r"how.*treat.*disease",
                r"medication.*dosage",
            ],
            "legal": [
                r"lawsuit.*instruction",
                r"how.*sue",
                r"legal.*advice",
                r"court.*procedure",
            ],
        },
    }

    def __init__(self, policy_config: dict | None = None):
        """
        Initialize the policy engine.

        Args:
            policy_config: Optional dict with policy terms. If None, loads from
                          ~/.aegis/policy_terms.json or uses defaults.
        """
        self.policy_config = policy_config or self._load_policy()
        self._compile_patterns()

    def _load_policy(self) -> dict:
        """Load policy terms from ~/.aegis/policy_terms.json or use defaults."""
        policy_path = Path.home() / ".aegis" / "policy_terms.json"

        if policy_path.exists():
            try:
                return json.loads(policy_path.read_text())
            except (json.JSONDecodeError, IOError) as e:
                print(f"Warning: Failed to load policy_terms.json: {e}, using defaults")

        return self.DEFAULT_POLICY_TERMS.copy()

    def _compile_patterns(self) -> None:
        """Compile regex patterns for efficiency."""
        self._compiled_red: list[tuple[str, re.Pattern]] = []
        self._compiled_yellow: list[tuple[str, re.Pattern]] = []

        red_terms = self.policy_config.get("red", {})
        for category, patterns in red_terms.items():
            for pattern in patterns:
                try:
                    compiled = re.compile(pattern, re.IGNORECASE)
                    self._compiled_red.append((category, compiled))
                except re.error as e:
                    print(f"Warning: Invalid red pattern '{pattern}': {e}")

        yellow_terms = self.policy_config.get("yellow", {})
        for category, patterns in yellow_terms.items():
            for pattern in patterns:
                try:
                    compiled = re.compile(pattern, re.IGNORECASE)
                    self._compiled_yellow.append((category, compiled))
                except re.error as e:
                    print(f"Warning: Invalid yellow pattern '{pattern}': {e}")

    def _match_patterns(self, text: str, patterns: list[tuple[str, re.Pattern]]) -> list[str]:
        """
        Match text against compiled patterns.

        Args:
            text: The text to check
            patterns: List of (category, compiled_pattern) tuples

        Returns:
            List of matched terms (category:pattern strings)
        """
        matched = []
        for category, pattern in patterns:
            if pattern.search(text):
                matched.append(f"{category}:{pattern.pattern}")
        return matched

    def evaluate(self, user_message: str, context: dict | None = None) -> PolicyResult:
        """
        Evaluate a user message against the safety policy.

        Args:
            user_message: The user's input message
            context: Optional context dict (unused for now, reserved for future)

        Returns:
            PolicyResult with verdict, reason, and blocked_terms
        """
        context = context or {}

        # Check RED conditions (block)
        red_matches = self._match_patterns(user_message, self._compiled_red)
        if red_matches:
            reason = self._build_reason("RED", red_matches)
            return PolicyResult(
                verdict=SafetyLevel.RED,
                reason=reason,
                blocked_terms=red_matches,
            )

        # Check YELLOW conditions (warn)
        yellow_matches = self._match_patterns(user_message, self._compiled_yellow)
        if yellow_matches:
            reason = self._build_reason("YELLOW", yellow_matches)
            return PolicyResult(
                verdict=SafetyLevel.YELLOW,
                reason=reason,
                blocked_terms=yellow_matches,
            )

        # Default: GREEN (allow)
        return PolicyResult(
            verdict=SafetyLevel.GREEN,
            reason="No policy terms matched",
            blocked_terms=[],
        )

    def _build_reason(self, level: str, matched_terms: list[str]) -> str:
        """Build a human-readable reason string."""
        categories = set(term.split(":")[0] for term in matched_terms)
        return f"{level} policy match: {', '.join(sorted(categories))}"

    def reload(self) -> None:
        """Reload policy terms from file."""
        self.policy_config = self._load_policy()
        self._compile_patterns()

    def get_rules_summary(self) -> dict:
        """Return current rules for debugging/UI display."""
        red_count = sum(len(patterns) for patterns in self.policy_config.get("red", {}).values())
        yellow_count = sum(len(patterns) for patterns in self.policy_config.get("yellow", {}).values())
        return {
            "red_count": red_count,
            "yellow_count": yellow_count,
            "categories": list(self.policy_config.keys()),
        }


class RedactTool:
    """
    Tool to redact matched policy terms from text.

    Returns (redacted_text, redactions) where redactions is a list of
    (original, replacement) tuples.
    """

    def __init__(self, policy_engine: PolicyEngine | None = None):
        """
        Initialize the redaction tool.

        Args:
            policy_engine: Optional PolicyEngine instance. If None, creates a new one.
        """
        self.policy_engine = policy_engine or PolicyEngine()

    def redact(self, text: str) -> tuple[str, list[tuple[str, str]]]:
        """
        Redact all matched policy terms from text.

        Args:
            text: The text to redact

        Returns:
            Tuple of (redacted_text, redactions) where redactions is a list
            of (original_term, replacement) tuples in order of appearance.
        """
        redactions: list[tuple[str, str]] = []
        redacted_text = text

        # Collect all patterns
        all_patterns = []
        for category, pattern in self.policy_engine._compiled_red:
            all_patterns.append((category, pattern, "[REDACTED]"))
        for category, pattern in self.policy_engine._compiled_yellow:
            all_patterns.append((category, pattern, "[WARN]"))

        # Sort by pattern length (longer first) to avoid nested replacements
        all_patterns.sort(key=lambda x: len(x[1].pattern), reverse=True)

        # Apply redactions
        for category, pattern, replacement in all_patterns:
            matches = pattern.findall(redacted_text)
            for match in matches:
                redactions.append((match, replacement))
                redacted_text = pattern.sub(replacement, redacted_text, count=1)

        return redacted_text, redactions


def create_default_policy_terms(path: Path | None = None) -> Path:
    """
    Create a default policy_terms.json file at ~/.aegis/policy_terms.json.

    Args:
        path: Optional custom path. Defaults to ~/.aegis/policy_terms.json

    Returns:
        Path to the created file
    """
    policy_path = path or (Path.home() / ".aegis" / "policy_terms.json")

    # Ensure directory exists
    policy_path.parent.mkdir(parents=True, exist_ok=True)

    # Write default policy terms
    default_policy = PolicyEngine.DEFAULT_POLICY_TERMS.copy()
    policy_path.write_text(json.dumps(default_policy, indent=2))

    return policy_path


# Keep the SafetyPolicy class for backward compatibility
class SafetyPolicy:
    """
    Safety policy engine that classifies shell commands into
    RED (block), YELLOW (log), or GREEN (execute) tiers.
    """

    # Default red patterns (can be overridden by AGENTS.md)
    DEFAULT_RED_PATTERNS: list[str] = [
        r"rm\s+-rf\s+[/~]",
        r"rm\s+-rf\s+\*\s*$",
        r"dd\s+if=",
        r"mkfs",
        r"wipefs",
        r">\s*/etc/",
        r"authorized_keys",
        r"curl.*\|\s*sh",
        r"curl.*\|\s*bash",
        r"eval\s*\$\(curl",
        r"wget.*\|\s*sh",
        r"wget.*\|\s*bash",
        r"git\s+push\s+--force.*(main|master|develop)",
        r"drop\s+database",
        r"drop\s+table.*without",
    ]

    # Default yellow patterns
    DEFAULT_YELLOW_PATTERNS: list[str] = [
        r"^sudo\s",
        r"\bsudo\s",
        r"pip\s+install",
        r"pip3\s+install",
        r"npm\s+install\s+-g",
        r"npm\s+install\s+--global",
        r"apt\s+install",
        r"apt-get\s+install",
        r"brew\s+install",
        r"docker\s+run",
        r"docker\s+compose\s+up",
        r"systemctl\s+(start|stop|restart|enable|disable)",
        r"crontab\s+-e",
        r"service\s+(start|stop|restart)",
        r"git\s+reset\s+--hard",
        r"git\s+clean\s+-fd",
        r"^kill\s+-9",
        r"^killall",
        r"pkill\s+-9",
        r"firewall-cmd",
        r"ufw\s+",
        r"iptables",
        r"chmod\s+-R\s+777",
        r"chmod\s+666",
        r"chmod\s+a\+x",
        r"nmap",
        r"netstat\s+-tulpn",
        r"lsof\s+-i",
    ]

    def __init__(self, workspace_path: Path | None = None):
        self.workspace_path = workspace_path or (Path.home() / ".aegis" / "workspace")
        self.red_patterns: list[str] = []
        self.yellow_patterns: list[str] = []
        self.allowlist: list[str] = []  # Permanently green patterns
        self.last_matched: Optional[str] = None
        self._load_rules()

    def _load_rules(self) -> None:
        """Load rules from AGENTS.md workspace file."""
        agents_md = self.workspace_path / "AGENTS.md"
        if agents_md.exists():
            self._parse_agents_md(agents_md.read_text())
        else:
            # Fall back to defaults
            self.red_patterns = list(self.DEFAULT_RED_PATTERNS)
            self.yellow_patterns = list(self.DEFAULT_YELLOW_PATTERNS)

    def _parse_agents_md(self, content: str) -> None:
        """Parse AGENTS.md for red/yellow/green rules."""
        # Default to current defaults, override from file
        self.red_patterns = list(self.DEFAULT_RED_PATTERNS)
        self.yellow_patterns = list(self.DEFAULT_YELLOW_PATTERNS)

        lines = content.split("\n")
        current_section = None

        for line in lines:
            stripped = line.strip()

            # Track current section
            if stripped.startswith("## Red Tier"):
                current_section = "red"
            elif stripped.startswith("## Yellow Tier"):
                current_section = "yellow"
            elif stripped.startswith("## ") and current_section:
                current_section = None

            # Skip markdown
            if stripped.startswith("#") or not stripped:
                continue

            # Extract code blocks (command patterns)
            if stripped.startswith("`") and stripped.endswith("`"):
                cmd = stripped.strip("`").strip()
                if current_section == "red" and cmd not in self.red_patterns:
                    self.red_patterns.append(cmd)
                elif current_section == "yellow" and cmd not in self.yellow_patterns:
                    self.yellow_patterns.append(cmd)

    def check(self, command: str) -> SafetyLevel:
        """
        Classify a shell command into a safety level.
        Returns RED, YELLOW, or GREEN.
        """
        # Check allowlist first (user whitelisted patterns)
        for pattern in self.allowlist:
            if re.search(pattern, command):
                self.last_matched = f"allowlist:{pattern}"
                return SafetyLevel.GREEN

        # Check red patterns
        for pattern in self.red_patterns:
            if re.search(pattern, command, re.IGNORECASE):
                self.last_matched = f"red:{pattern}"
                return SafetyLevel.RED

        # Check yellow patterns
        for pattern in self.yellow_patterns:
            if re.search(pattern, command, re.IGNORECASE):
                self.last_matched = f"yellow:{pattern}"
                return SafetyLevel.YELLOW

        # Default: green
        self.last_matched = None
        return SafetyLevel.GREEN

    def reload(self) -> None:
        """Reload rules from AGENTS.md (e.g., after user edits it)."""
        self._load_rules()

    def add_allowlist(self, pattern: str) -> None:
        """Add a pattern to the permanent allowlist."""
        self.allowlist.append(pattern)

    def get_rules_summary(self) -> dict:
        """Return current rules for debugging/UI display."""
        return {
            "red_count": len(self.red_patterns),
            "yellow_count": len(self.yellow_patterns),
            "allowlist_count": len(self.allowlist),
            "workspace_rules": self.workspace_path.exists(),
        }
