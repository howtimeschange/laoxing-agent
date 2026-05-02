"""
Skill Manager — Manages skill discovery, loading, and execution.

Skills are directories containing a SKILL.md manifest and optional
reference/scripts subdirectories.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import structlog

from aegis.config import AegisConfig

log = structlog.get_logger()


class SkillManager:
    """
    Manages the skill ecosystem: discovery, loading, and listing.

    Skills are stored in the skills_dir (default: ~/.hermes/skills)
    as individual directories, each containing a SKILL.md manifest.
    """

    def __init__(self, skills_dir: Path, config: AegisConfig | None = None):
        """
        Initialize the skill manager.

        Args:
            skills_dir: Directory containing skill packages
            config: Optional AegisConfig for additional settings
        """
        self.skills_dir = skills_dir
        self.config = config or AegisConfig()
        self._skills_cache: dict[str, dict[str, Any]] | None = None

    def list_skills(self) -> list[dict[str, Any]]:
        """
        List all available skills with their metadata.

        Returns:
            List of skill dictionaries with keys:
            - name: Skill identifier (directory name)
            - description: Skill description from SKILL.md
            - category: Skill category (derived from path or manifest)
        """
        self._ensure_cache()
        return list(self._skills_cache.values())

    def _ensure_cache(self) -> None:
        """Build the skills cache if not already built."""
        if self._skills_cache is not None:
            return

        self._skills_cache = {}
        if not self.skills_dir.exists():
            log.warning("skills_dir_not_found", path=str(self.skills_dir))
            return

        for skill_path in self.skills_dir.iterdir():
            if not skill_path.is_dir():
                continue

            skill_id = skill_path.name
            skill_md = skill_path / "SKILL.md"

            description = ""
            category = "general"

            if skill_md.exists():
                try:
                    content = skill_md.read_text()
                    description = self._extract_description(content)
                    category = self._extract_category(content)
                except Exception as e:
                    log.warning("failed_to_read_skill_md", skill_id=skill_id, error=str(e))

            self._skills_cache[skill_id] = {
                "name": skill_id,
                "description": description,
                "category": category,
            }

        log.info("skills_cache_built", count=len(self._skills_cache))

    def _extract_description(self, content: str) -> str:
        """
        Extract description from SKILL.md content.

        Args:
            content: Raw SKILL.md content

        Returns:
            Description string (first paragraph or frontmatter description)
        """
        lines = content.split("\n")
        in_frontmatter = False
        description_lines: list[str] = []
        capturing_description = False

        for line in lines:
            stripped = line.strip()

            # Handle frontmatter
            if stripped == "---":
                if not in_frontmatter:
                    in_frontmatter = True
                    continue
                else:
                    in_frontmatter = False
                    continue

            # In frontmatter, look for description
            if in_frontmatter:
                if stripped.startswith("description:"):
                    desc = stripped[len("description:"):].strip().strip('"').strip("'")
                    return desc
                continue

            # After frontmatter, first non-empty non-heading line is description
            if not capturing_description:
                if stripped and not stripped.startswith("#"):
                    capturing_description = True
                    description_lines.append(stripped)
                elif stripped.startswith("#"):
                    # Hit a heading without finding description
                    break
            else:
                if not stripped or stripped.startswith("#"):
                    break
                description_lines.append(stripped)

        return " ".join(description_lines) if description_lines else ""

    def _extract_category(self, content: str) -> str:
        """
        Extract category from SKILL.md content.

        Args:
            content: Raw SKILL.md content

        Returns:
            Category string (defaults to 'general')
        """
        lines = content.split("\n")
        in_frontmatter = False

        for line in lines:
            stripped = line.strip()

            if stripped == "---":
                if not in_frontmatter:
                    in_frontmatter = True
                    continue
                else:
                    in_frontmatter = False
                    continue

            if in_frontmatter:
                if stripped.startswith("category:"):
                    return stripped[len("category:"):].strip().strip('"').strip("'")

        return "general"

    def load_skill(self, name: str) -> str:
        """
        Load the full SKILL.md content for a skill.

        Args:
            name: Skill identifier (directory name)

        Returns:
            Full SKILL.md content as string

        Raises:
            FileNotFoundError: If skill doesn't exist
        """
        skill_path = self.skills_dir / name / "SKILL.md"

        if not skill_path.exists():
            raise FileNotFoundError(f"Skill not found: {name}")

        try:
            return skill_path.read_text()
        except Exception as e:
            log.error("failed_to_load_skill", skill=name, error=str(e))
            raise

    def skill_exists(self, name: str) -> bool:
        """
        Check if a skill exists.

        Args:
            name: Skill identifier (directory name)

        Returns:
            True if skill exists, False otherwise
        """
        skill_path = self.skills_dir / name / "SKILL.md"
        return skill_path.exists()

    def get_skill_path(self, name: str) -> Path | None:
        """
        Get the filesystem path for a skill.

        Args:
            name: Skill identifier (directory name)

        Returns:
            Path to the skill directory, or None if not found
        """
        skill_path = self.skills_dir / name
        if skill_path.exists() and skill_path.is_dir():
            return skill_path
        return None

    def reload(self) -> None:
        """Clear the skills cache and rebuild it on next access."""
        self._skills_cache = None
        log.info("skills_cache_cleared")
