"""
Goal Mode Master Agent — Orchestrates autonomous goal pursuit.

This module implements the GoalMaster class that manages the lifecycle
of goals: planning, subagent spawning, progress monitoring, and criteria
evaluation.
"""

from __future__ import annotations

import asyncio
import json
import logging
import subprocess
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import structlog

from aegis.config import AegisConfig
from aegis.memory.db import Database, Goal

log = structlog.get_logger()


@dataclass
class GoalPlan:
    """Represents a plan for achieving a goal."""
    goal_id: str
    sub_tasks: list[dict[str, str]]  # List of {task_id, description, status}
    current_task_index: int = 0


class GoalMaster:
    """
    Master Agent that orchestrates Subagents for Goal Mode.

    Goal Mode enables autonomous, long-running (100+ hour) goal pursuit
    with automatic verification. The Master Agent:

    1. Decomposes goals into sub-tasks
    2. Spawns subagents to work on sub-tasks
    3. Monitors progress through checkpoints
    4. Evaluates criteria to determine completion
    5. Iterates/refines approach when criteria not met
    6. Continues until criteria met or max iterations reached
    """

    MAX_ITERATIONS = 50  # Maximum goal cycles before giving up
    CHECKPOINT_INTERVAL = 5  # Save checkpoint every N iterations

    def __init__(
        self,
        db: Database,
        config: AegisConfig,
        agent: Any,  # AegisAgent instance
    ):
        """
        Initialize the Goal Master.

        Args:
            db: Database instance for state persistence
            config: AegisConfig for workspace and model settings
            agent: AegisAgent instance for executing subagent tasks
        """
        self.db = db
        self.config = config
        self.agent = agent
        self._running_goals: dict[str, asyncio.Task] = {}
        self._stop_events: dict[str, asyncio.Event] = {}

    async def run_goal(self, goal_id: str) -> dict[str, Any]:
        """
        Execute a goal autonomously until criteria are met or stopped.

        Args:
            goal_id: The goal identifier (e.g., "G-001")

        Returns:
            Dict with goal execution results
        """
        log.info("goal_master_starting", goal_id=goal_id)

        # Load goal from database
        goal = await self.db.goal_get(goal_id)
        if not goal:
            log.error("goal_not_found", goal_id=goal_id)
            return {"success": False, "error": f"Goal not found: {goal_id}"}

        if goal.status not in ("active", "paused"):
            log.warning("goal_not_active", goal_id=goal_id, status=goal.status)
            return {"success": False, "error": f"Goal is not active: {goal.status}"}

        # Create stop event for this goal
        stop_event = asyncio.Event()
        self._stop_events[goal_id] = stop_event

        # Log start event
        await self.db.goal_event_log(goal_id, "started", {
            "title": goal.title,
            "criteria": goal.criteria,
        })

        try:
            iteration = 0
            while iteration < self.MAX_ITERATIONS:
                # Check if stopped
                if stop_event.is_set():
                    log.info("goal_stopped", goal_id=goal_id)
                    await self.db.goal_update_status(goal_id, "stopped")
                    await self.db.goal_event_log(goal_id, "stopped", {"reason": "user_stopped"})
                    break

                # Update status to active
                await self.db.goal_update_status(goal_id, "active")

                # Create initial plan (decompose goal into sub-tasks)
                plan = await self._create_plan(goal)
                log.info("goal_plan_created", goal_id=goal_id, sub_tasks=len(plan.sub_tasks))

                # Spawn subagents for each sub-task
                for i, sub_task in enumerate(plan.sub_tasks):
                    if stop_event.is_set():
                        break

                    # Save checkpoint periodically
                    if iteration > 0 and iteration % self.CHECKPOINT_INTERVAL == 0:
                        await self._save_checkpoint(goal, plan, iteration)

                    result = await self._spawn_subagent(goal_id, sub_task["description"], goal.current_version)
                    log.info("subagent_completed", goal_id=goal_id, task_id=sub_task["task_id"], result=result)

                    # Increment subagent count
                    await self.db.goal_increment_subagent(goal_id)

                # Evaluate criteria
                criteria_result = await self._evaluate_criteria(goal)
                log.info("criteria_evaluated", goal_id=goal_id, result=criteria_result)

                # Log criteria check event
                await self.db.goal_event_log(goal_id, "criteria_check", {
                    "all_met": criteria_result["all_met"],
                    "results": criteria_result["criteria_results"],
                    "iteration": iteration,
                })

                # Check if all criteria met
                if criteria_result["all_met"]:
                    log.info("goal_completed", goal_id=goal_id)
                    await self.db.goal_update_status(goal_id, "completed")
                    await self.db.goal_event_log(goal_id, "completed", {
                        "iteration": iteration,
                        "criteria_results": criteria_result["criteria_results"],
                    })
                    return {
                        "success": True,
                        "goal_id": goal_id,
                        "iterations": iteration,
                        "criteria_results": criteria_result["criteria_results"],
                    }

                # Not met - continue iterating
                iteration += 1

                # Brief pause between iterations
                await asyncio.sleep(1)

            # Max iterations reached
            log.warning("goal_max_iterations", goal_id=goal_id, iterations=iteration)
            await self.db.goal_update_status(goal_id, "failed")
            await self.db.goal_event_log(goal_id, "stopped", {
                "reason": "max_iterations_reached",
                "iterations": iteration,
            })
            return {
                "success": False,
                "goal_id": goal_id,
                "error": "max_iterations_reached",
                "iterations": iteration,
            }

        except Exception as e:
            log.error("goal_execution_error", goal_id=goal_id, error=str(e))
            await self.db.goal_update_status(goal_id, "failed")
            await self.db.goal_event_log(goal_id, "stopped", {"reason": f"error: {e}"})
            return {"success": False, "goal_id": goal_id, "error": str(e)}
        finally:
            self._stop_events.pop(goal_id, None)

    async def _create_plan(self, goal: Goal) -> GoalPlan:
        """
        Create a plan by decomposing the goal into sub-tasks.

        Args:
            goal: The Goal to decompose

        Returns:
            GoalPlan with sub-tasks
        """
        # For now, create a simple single-task plan
        # In a full implementation, this would use the LLM to decompose
        sub_tasks = [
            {
                "task_id": f"task-{uuid.uuid4().hex[:8]}",
                "description": goal.goal_text,
                "status": "pending",
            }
        ]

        return GoalPlan(
            goal_id=goal.id,
            sub_tasks=sub_tasks,
            current_task_index=0,
        )

    async def _spawn_subagent(self, goal_id: str, sub_task: str, version: str) -> dict[str, Any]:
        """
        Spawn a subagent for a specific sub-task.

        Args:
            goal_id: Parent goal ID
            sub_task: Description of the sub-task to execute
            version: Current version string (e.g., "v0001")

        Returns:
            Dict with subagent execution results
        """
        checkpoint_id = f"cp-{uuid.uuid4().hex[:8]}"

        # Save subagent state to checkpoint
        state = {
            "task": sub_task,
            "version": version,
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        checkpoint = await self.db.goal_checkpoint_save(
            goal_id=goal_id,
            version=version,
            checkpoint_name=checkpoint_id,
            state=state,
        )
        log.debug("checkpoint_saved", goal_id=goal_id, checkpoint_id=checkpoint_id)

        # Call agent with sub-task prompt
        # Create a session for this subagent
        session_id = f"goal-{goal_id}-{checkpoint_id}"
        try:
            # Create session
            await self.db.create_session(
                session_id=session_id,
                channel="goal_agent",
                user_id="goal_master",
                model=self.config.model.model,
            )

            # Run agent conversation
            response_parts = []
            async for chunk in self.agent.chat(
                session_id=session_id,
                message=sub_task,
            ):
                response_parts.append(chunk)

            response = "".join(response_parts)

            # Save results to checkpoint
            updated_state = state.copy()
            updated_state["completed_at"] = datetime.now(timezone.utc).isoformat()
            updated_state["response"] = response
            updated_state["success"] = True

            await self.db.goal_checkpoint_save(
                goal_id=goal_id,
                version=version,
                checkpoint_name=checkpoint_id,
                state=updated_state,
            )

            return {
                "checkpoint_id": checkpoint_id,
                "success": True,
                "response": response,
            }

        except Exception as e:
            log.error("subagent_error", goal_id=goal_id, error=str(e))
            updated_state = state.copy()
            updated_state["completed_at"] = datetime.now(timezone.utc).isoformat()
            updated_state["error"] = str(e)
            updated_state["success"] = False

            await self.db.goal_checkpoint_save(
                goal_id=goal_id,
                version=version,
                checkpoint_name=checkpoint_id,
                state=updated_state,
            )

            return {
                "checkpoint_id": checkpoint_id,
                "success": False,
                "error": str(e),
            }

    async def _evaluate_criteria(self, goal: Goal) -> dict[str, Any]:
        """
        Evaluate if all criteria for a goal are met.

        Args:
            goal: The Goal to evaluate

        Returns:
            Dict with criteria evaluation results:
            - all_met: bool indicating if all criteria pass
            - criteria_results: dict mapping criterion to result status
        """
        criteria_results: dict[str, str] = {}

        for criterion in goal.criteria:
            # Determine criterion type and evaluate
            criterion_lower = criterion.lower()

            if criterion_lower.startswith("test"):
                # Test-based criterion: run tests
                result = await self._evaluate_test_criterion(criterion, goal)
                criteria_results[criterion] = result
            elif criterion_lower.startswith("output-diff"):
                # Output diff criterion
                result = await self._evaluate_output_diff_criterion(criterion, goal)
                criteria_results[criterion] = result
            elif criterion_lower.startswith("structural"):
                # Structural criterion: check file structure
                result = await self._evaluate_structural_criterion(criterion, goal)
                criteria_results[criterion] = result
            elif criterion_lower.startswith("build"):
                # Build-based criterion: run build command
                result = await self._evaluate_build_criterion(criterion, goal)
                criteria_results[criterion] = result
            else:
                # Default: mark as unknown (requires human evaluation)
                criteria_results[criterion] = "unknown"

        all_met = bool(criteria_results) and all(
            r == "pass" for r in criteria_results.values()
        )

        return {
            "all_met": all_met,
            "criteria_results": criteria_results,
        }

    async def evaluate_goal(self, goal_id: str) -> dict[str, Any]:
        """Evaluate persisted goal criteria without running subagents."""
        goal = await self.db.goal_get(goal_id)
        if not goal:
            return {"success": False, "error": f"Goal not found: {goal_id}"}

        criteria_result = await self._evaluate_criteria(goal)
        await self.db.goal_event_log(goal_id, "criteria_check", {
            "all_met": criteria_result["all_met"],
            "results": criteria_result["criteria_results"],
        })
        return {
            "goal_id": goal_id,
            "status": goal.status,
            "criteria_results": criteria_result["criteria_results"],
            "all_met": criteria_result["all_met"],
        }

    async def _evaluate_test_criterion(self, criterion: str, goal: Goal) -> str:
        """Evaluate a test-based criterion."""
        # Extract test command/path from criterion
        # Format: "test: pytest tests/ or test: npm test"
        test_part = criterion.split(":", 1)[1].strip() if ":" in criterion else ""

        if not test_part:
            return "unknown"

        # Get goal directory
        goal_dir = Path.home() / ".aegis" / "workspace" / "goals" / goal.id
        test_path = goal_dir / "tests_v0001"

        try:
            # Try to run the test command
            result = subprocess.run(
                test_part,
                shell=True,
                cwd=str(test_path),
                capture_output=True,
                text=True,
                timeout=300,
            )

            if result.returncode == 0:
                return "pass"
            else:
                return "fail"
        except subprocess.TimeoutExpired:
            return "timeout"
        except Exception as e:
            log.warning("test_evaluation_error", error=str(e))
            return "error"

    async def _evaluate_output_diff_criterion(self, criterion: str, goal: Goal) -> str:
        """Evaluate an output-diff criterion."""
        # Format: "output-diff: expected_output.txt"
        # Compare actual output to expected
        return "unknown"

    async def _evaluate_structural_criterion(self, criterion: str, goal: Goal) -> str:
        """Evaluate a structural criterion (check file structure)."""
        # Format: "structural: require file1.js, file2.js"
        return "unknown"

    async def _evaluate_build_criterion(self, criterion: str, goal: Goal) -> str:
        """Evaluate a build-based criterion."""
        # Format: "build: npm run build"
        build_part = criterion.split(":", 1)[1].strip() if ":" in criterion else ""

        if not build_part:
            return "unknown"

        # Get goal directory
        goal_dir = Path.home() / ".aegis" / "workspace" / "goals" / goal.id
        code_path = goal_dir / f"code_{goal.current_version}"

        try:
            result = subprocess.run(
                build_part,
                shell=True,
                cwd=str(code_path),
                capture_output=True,
                text=True,
                timeout=300,
            )

            if result.returncode == 0:
                return "pass"
            else:
                return "fail"
        except subprocess.TimeoutExpired:
            return "timeout"
        except Exception as e:
            log.warning("build_evaluation_error", error=str(e))
            return "error"

    async def _save_checkpoint(self, goal: Goal, plan: GoalPlan, iteration: int) -> None:
        """Save a checkpoint for the current goal state."""
        state = {
            "iteration": iteration,
            "plan": {
                "sub_tasks": plan.sub_tasks,
                "current_task_index": plan.current_task_index,
            },
            "saved_at": datetime.now(timezone.utc).isoformat(),
        }

        await self.db.goal_checkpoint_save(
            goal_id=goal.id,
            version=goal.current_version,
            checkpoint_name=f"auto-{iteration}",
            state=state,
        )
        log.debug("auto_checkpoint_saved", goal_id=goal.id, iteration=iteration)

    async def stop_goal(self, goal_id: str) -> dict[str, Any]:
        """
        Stop a running goal.

        Args:
            goal_id: The goal identifier to stop

        Returns:
            Dict with stop confirmation
        """
        if goal_id in self._stop_events:
            self._stop_events[goal_id].set()
            log.info("goal_stop_signal_sent", goal_id=goal_id)
            return {"success": True, "goal_id": goal_id, "status": "stopping"}
        else:
            # Goal not running in this instance, but mark as stopped in DB
            await self.db.goal_update_status(goal_id, "stopped")
            return {"success": True, "goal_id": goal_id, "status": "stopped"}

    async def check_goal(self, goal_id: str) -> dict[str, Any]:
        """
        Check the current status of a goal.

        Args:
            goal_id: The goal identifier to check

        Returns:
            Dict with goal status and progress
        """
        goal = await self.db.goal_get(goal_id)
        if not goal:
            return {"success": False, "error": f"Goal not found: {goal_id}"}

        events = await self.db.goal_events_list(goal_id)

        return {
            "success": True,
            "goal": {
                "id": goal.id,
                "title": goal.title,
                "status": goal.status,
                "current_version": goal.current_version,
                "subagent_count": goal.subagent_count,
                "total_tokens": goal.total_tokens,
                "created_at": goal.created_at,
                "updated_at": goal.updated_at,
                "completed_at": goal.completed_at,
            },
            "events": [
                {"event_type": e.event_type, "details": e.details, "created_at": e.created_at}
                for e in events
            ],
        }
