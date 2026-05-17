"""
Aegis Agent Runtime — Core chat agent loop.

This module implements the main AegisAgent class that handles:
- LLM API calls (OpenAI-compatible)
- Tool dispatch and execution
- Context building from memory + workspace
- Streaming responses via async generators
- Session management
- Built-in skills
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import subprocess
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncGenerator

import aiohttp

from aegis.memory.db import Database, Message
from aegis.prompt_builder import PromptBuilder
from aegis.tools.registry import registry as tool_registry
from aegis.workspace.bootstrap import DEFAULT_WORKSPACE_TEMPLATE

log = logging.getLogger(__name__)


# ─── Configuration ────────────────────────────────────────────────────────────


@dataclass
class LLMConfig:
    """LLM provider configuration."""
    api_base: str = "https://api.minimaxi.chat/v1"
    api_key: str = ""
    default_model: str = "MiniMax/M2.7-highspeed"
    max_tokens: int = 8192
    temperature: float = 0.7
    timeout: float = 120.0


@dataclass
class AegisConfig:
    """Aegis agent configuration."""
    workspace_path: Path = field(default_factory=lambda: Path.home() / ".aegis" / "workspace")
    skills_path: Path = field(default_factory=lambda: Path.home() / ".aegis" / "workspace" / "skills")
    sessions_path: Path = field(default_factory=lambda: Path.home() / ".aegis" / "sessions")
    max_context_messages: int = 50
    max_token_budget: int = 100000
    llm: LLMConfig = field(default_factory=LLMConfig)


# ─── Tool Definitions ───────────────────────────────────────────────────────


TOOL_SCHEMAS = [
    {
        "name": "terminal",
        "description": "Execute a shell command on the local system.",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "The shell command to execute."},
                "workdir": {"type": "string", "description": "Working directory for the command."},
            },
            "required": ["command"],
        },
    },
    {
        "name": "read_file",
        "description": "Read the contents of a file.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Absolute or relative path to the file."},
                "offset": {"type": "integer", "description": "Line number to start reading from (1-indexed)."},
                "limit": {"type": "integer", "description": "Maximum number of lines to read."},
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Write content to a file, creating it if it doesn't exist.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file."},
                "content": {"type": "string", "description": "Content to write to the file."},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "patch",
        "description": "Apply a find-and-replace edit to a file.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file."},
                "old_string": {"type": "string", "description": "Text to find in the file."},
                "new_string": {"type": "string", "description": "Replacement text."},
            },
            "required": ["path", "old_string", "new_string"],
        },
    },
    {
        "name": "search_files",
        "description": "Search for a regex pattern in files.",
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Regex pattern to search for."},
                "path": {"type": "string", "description": "Directory path to search in."},
            },
            "required": ["pattern"],
        },
    },
    {
        "name": "browser_navigate",
        "description": "Navigate to a URL in the browser.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "URL to navigate to."},
            },
            "required": ["url"],
        },
    },
    {
        "name": "browser_snapshot",
        "description": "Get a snapshot of the current browser page.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "browser_click",
        "description": "Click an element on the page.",
        "parameters": {
            "type": "object",
            "properties": {
                "ref": {"type": "string", "description": "Element reference (CSS selector or text pattern)."},
            },
            "required": ["ref"],
        },
    },
    {
        "name": "browser_type",
        "description": "Type text into an element.",
        "parameters": {
            "type": "object",
            "properties": {
                "ref": {"type": "string", "description": "Element reference."},
                "text": {"type": "string", "description": "Text to type."},
            },
            "required": ["ref", "text"],
        },
    },
    {
        "name": "browser_scroll",
        "description": "Scroll the browser page.",
        "parameters": {
            "type": "object",
            "properties": {
                "direction": {"type": "string", "description": "Direction: 'up', 'down', 'top', 'bottom'."},
            },
            "required": ["direction"],
        },
    },
    {
        "name": "browser_press",
        "description": "Press a keyboard key.",
        "parameters": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Key name (e.g., 'Enter', 'Escape', 'Tab')."},
            },
            "required": ["key"],
        },
    },
    {
        "name": "memory_search",
        "description": "Search the agent's memory for relevant information.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "memory_save",
        "description": "Save information to the agent's memory.",
        "parameters": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Content to save."},
                "target": {"type": "string", "description": "Memory key/target."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "delegate_task",
        "description": "Delegate a task to a subagent.",
        "parameters": {
            "type": "object",
            "properties": {
                "goal": {"type": "string", "description": "The goal for the subagent."},
                "context": {"type": "string", "description": "Additional context."},
            },
            "required": ["goal"],
        },
    },
    {
        "name": "cronjob_create",
        "description": "Create a scheduled cronjob.",
        "parameters": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "Prompt to run on schedule."},
                "schedule": {"type": "string", "description": "Cron schedule (e.g., '*/5 * * * *')."},
                "name": {"type": "string", "description": "Job name."},
            },
            "required": ["prompt", "schedule"],
        },
    },
    {
        "name": "skill_list",
        "description": "List all available skills.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "skill_load",
        "description": "Load a skill's content.",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Skill name."},
            },
            "required": ["name"],
        },
    },
    {
        "name": "send_message",
        "description": "Send a message to a target (user, channel, etc.).",
        "parameters": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Target identifier."},
                "message": {"type": "string", "description": "Message to send."},
            },
            "required": ["target", "message"],
        },
    },
    {
        "name": "todo_list",
        "description": "List all todos.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "todo_write",
        "description": "Write/update the todo list.",
        "parameters": {
            "type": "object",
            "properties": {
                "todos": {
                    "type": "array",
                    "description": "List of todo items.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "content": {"type": "string"},
                            "done": {"type": "boolean"},
                        },
                    },
                },
            },
            "required": ["todos"],
        },
    },
]


def openai_tool_schemas() -> list[dict[str, Any]]:
    """Return tool schemas in OpenAI-compatible function-tool format."""
    return tool_registry.get_openai_tools()


# ─── Built-in Skills ─────────────────────────────────────────────────────────


BUILTIN_SKILLS = {
    "@skill": """\
# @skill — Skill Management

Use these tools to manage skills:

- `skill_list()` — List all available skills
- `skill_load(name)` — Load the content of a specific skill

## Creating a New Skill

After solving a complex problem, consider saving it as a skill:

1. Identify the core steps that solved the problem
2. Use `skill_create` to save the skill with:
   - A unique ID
   - A name and description
   - Trigger keywords
   - The steps as skill content

## Skill Structure

Skills are stored in `~/.aegis/skills/<skill_id>/SKILL.md`

Each skill has:
- Manifest with name, description, triggers
- Content explaining how to use it
- Optional reference files
""",
    "@memory": """\
# @memory — Long-term Memory System

The agent maintains a two-tier memory system:

## Tools

- `memory_search(query)` — Search memory for relevant information
- `memory_save(content, target?)` — Save information to memory

## Memory Organization

Memory is stored in SQLite and mirrored to markdown files:
- `~/.aegis/workspace/MEMORY.md` — Long-term memory
- `~/.aegis/workspace/memory/YYYY-MM-DD.md` — Daily logs

## Best Practices

1. Save important decisions and context
2. Record patterns that worked well
3. Note technical preferences and conventions
4. Log significant discoveries
""",
    "@todo": """\
# @todo — Task Tracking

Manage tasks and todo items:

## Tools

- `todo_list()` — List all todos
- `todo_write(todos)` — Write/update the todo list

## Todo Format

```json
[
  {"id": "1", "content": "Task description", "done": false},
  {"id": "2", "content": "Another task", "done": true}
]
```

## Usage

- Use todo_list to see current tasks
- Use todo_write to add, update, or complete tasks
- Todo items persist across sessions
""",
    "@browser": """\
# @browser — Browser Automation

Control a web browser to interact with websites:

## Tools

- `browser_navigate(url)` — Navigate to a URL
- `browser_snapshot()` — Get current page content
- `browser_click(ref)` — Click an element (CSS selector or text)
- `browser_type(ref, text)` — Type into an input field
- `browser_scroll(direction)` — Scroll: 'up', 'down', 'top', 'bottom'
- `browser_press(key)` — Press a keyboard key

## Examples

```
browser_navigate("https://github.com")
browser_click("#readme")  # Click element with id=readme
browser_type("input[name=q]", "search query")
browser_scroll("down")
browser_press("Enter")
```

## Tips

- Use browser_snapshot to see current page state
- Click accepts CSS selectors or text content
- Scroll by "up"/"down" or to "top"/"bottom"
""",
    "@terminal": """\
# @terminal — Shell Command Execution

Execute shell commands on the local system:

## Tool

- `terminal(command, workdir?)` — Execute a shell command

## Safety

Commands are classified into tiers:

### GREEN (execute freely)
Most standard commands are green tier.

### YELLOW (execute + log)
Commands like `sudo`, `pip install`, `docker run` are logged.

### RED (block + confirm)
Destructive commands like `rm -rf /` require explicit approval.

## Best Practices

1. Use `terminal` for: builds, installs, git, processes, scripts
2. Don't use for: reading files (use `read_file`), editing (use `patch`)
3. Check workdir when command depends on location
4. Prefer specific commands over complex pipes

## Examples

```
terminal("ls -la")
terminal("git status", workdir="/path/to/repo")
terminal("python -m pytest tests/")
```
""",
    "@file": """\
# @file — File Operations

Read, write, and edit files:

## Tools

- `read_file(path, offset?, limit?)` — Read a file
- `write_file(path, content)` — Write/create a file
- `patch(path, old_string, new_string)` — Edit by find-and-replace
- `search_files(pattern, path?)` — Search files with regex

## Best Practices

1. Use `read_file` before editing — know current state
2. Use `patch` for targeted edits — safer than write_file
3. Use `search_files` to find patterns across files
4. Include line numbers in patch old_string for precision

## Examples

```
read_file("~/.aegis/workspace/MEMORY.md")
read_file("main.py", offset=100, limit=50)
patch("config.py", "DEBUG = True", "DEBUG = False")
search_files("TODO", path="src/")
search_files("class\\s+\\w+", path=".")
```

## Tips

- read_file shows line numbers for reference
- patch uses fuzzy matching for minor whitespace differences
- search_files supports full regex patterns
""",
}


# ─── Agent Implementation ───────────────────────────────────────────────────


class ToolExecutionError(Exception):
    """Raised when a tool execution fails."""
    def __init__(self, tool_name: str, message: str):
        self.tool_name = tool_name
        self.message = message
        super().__init__(f"{tool_name}: {message}")


class AegisAgent:
    """
    The core agent that handles conversation with tool calling.

    Implements:
    - LLM API calls with function calling
    - Tool dispatch and execution
    - Context building from workspace + memory
    - Streaming responses via async generators
    - Session management
    """

    def __init__(self, db: Database, config: AegisConfig | None = None):
        self.db = db
        self.config = config or AegisConfig()
        self._tool_registry: dict[str, callable] = {}
        self._browser_session: dict[str, Any] = {}
        self._interrupt_events: dict[str, asyncio.Event] = {}
        self._register_tools()

    def _register_tools(self) -> None:
        """Register all available tools."""
        self._tool_registry = {
            "terminal": self._tool_terminal,
            "read_file": self._tool_read_file,
            "write_file": self._tool_write_file,
            "patch": self._tool_patch,
            "search_files": self._tool_search_files,
            "browser_navigate": self._tool_browser_navigate,
            "browser_snapshot": self._tool_browser_snapshot,
            "browser_click": self._tool_browser_click,
            "browser_type": self._tool_browser_type,
            "browser_scroll": self._tool_browser_scroll,
            "browser_press": self._tool_browser_press,
            "memory_search": self._tool_memory_search,
            "memory_save": self._tool_memory_save,
            "delegate_task": self._tool_delegate_task,
            "cronjob_create": self._tool_cronjob_create,
            "skill_list": self._tool_skill_list,
            "skills_list": self._tool_skill_list,
            "skill_load": self._tool_skill_load,
            "skill_view": self._tool_skill_view,
            "skill_manage": self._tool_skill_manage,
            "send_message": self._tool_send_message,
            "todo_list": self._tool_todo_list,
            "todo_read": self._tool_todo_list,
            "todo_write": self._tool_todo_write,
            "session_search": self._tool_session_search,
        }

    async def chat(
        self,
        session_id: str,
        message: str,
        model_override: str | None = None,
    ) -> AsyncGenerator[str, None]:
        """
        Main chat loop. Takes user message, processes it, yields streaming responses.

        Args:
            session_id: The conversation session ID
            message: The user's message
            model_override: Optional model name override

        Yields:
            Streaming text chunks from the LLM response
        """
        # Get or create session
        session = await self.db.get_session(session_id)
        if not session:
            session = await self.db.create_session(
                session_id=session_id,
                channel="cli",
                user_id="local",
                model=self.config.llm.default_model,
            )

        # Save user message
        user_msg_id = str(uuid.uuid4())
        await self.db.add_message(user_msg_id, session_id, "user", message)

        # Load conversation history
        messages = await self.db.get_messages(session_id, limit=self.config.max_context_messages)

        # Build workspace context
        workspace_context = await self._load_workspace_context()

        # Build system prompt
        system_prompt = self._build_system_prompt(workspace_context)

        # Build messages for LLM
        llm_messages = [{"role": "system", "content": system_prompt}]

        # Add conversation history
        for m in messages:
            if m.role == "tool":
                llm_messages.append({
                    "role": "tool",
                    "content": m.content,
                    "tool_call_id": m.tool_name,
                })
            else:
                llm_messages.append({"role": m.role, "content": m.content})

        # Add user message
        llm_messages.append({"role": "user", "content": message})

        # Model selection
        model = model_override or session.model or self.config.llm.default_model
        if model in {"", "default", None}:
            model = self.config.llm.default_model

        # Track accumulated response
        accumulated_response = ""
        tool_calls_buffer: list[dict] = []

        # Main LLM interaction loop
        max_iterations = 20
        iteration = 0

        while iteration < max_iterations:
            iteration += 1

            # Check for interruption
            if session_id in self._interrupt_events:
                evt = self._interrupt_events[session_id]
                evt.set()
                del self._interrupt_events[session_id]
                break

            # Call LLM
            response_text = ""
            finish_reason = ""

            try:
                async for chunk in self._call_llm_stream(model, llm_messages):
                    if isinstance(chunk, dict):
                        if chunk.get("type") == "content":
                            content = str(chunk.get("content", ""))
                            if content:
                                response_text += content
                                yield content
                        elif chunk.get("type") == "tool_calls":
                            tool_calls_buffer.extend(chunk.get("tool_calls") or [])
                        continue

                    if chunk:
                        response_text += chunk
                        yield chunk

                # Parse response for tool calls
                # After streaming, we need to get the full response
                # For now, collect what we have
                accumulated_response += response_text

                # Check if response contains tool calls
                # The LLM should format tool calls in a specific way
                # Look for function call patterns
                tool_calls = tool_calls_buffer or self._extract_tool_calls(response_text)
                tool_calls_buffer = []

                if not tool_calls:
                    # No tool calls, we're done
                    break

                assistant_message: dict[str, Any] = {
                    "role": "assistant",
                    "content": response_text or "",
                    "tool_calls": [],
                }
                normalized_tool_calls: list[dict[str, Any]] = []
                for index, tool_call in enumerate(tool_calls):
                    tool_name = tool_call.get("name")
                    tool_args = tool_call.get("arguments", {})
                    if isinstance(tool_args, str):
                        try:
                            tool_args = json.loads(tool_args or "{}")
                        except json.JSONDecodeError:
                            tool_args = {}
                    if not isinstance(tool_args, dict):
                        tool_args = {}
                    tool_call_id = tool_call.get("id") or f"call_{iteration}_{index}_{tool_name}"
                    normalized = {
                        "id": tool_call_id,
                        "name": tool_name,
                        "arguments": tool_args,
                    }
                    normalized_tool_calls.append(normalized)
                    assistant_message["tool_calls"].append({
                        "id": tool_call_id,
                        "type": "function",
                        "function": {
                            "name": tool_name,
                            "arguments": json.dumps(tool_args, ensure_ascii=False),
                        },
                    })
                llm_messages.append(assistant_message)

                # Execute tool calls
                for tool_call in normalized_tool_calls:
                    tool_name = tool_call.get("name")
                    tool_args = tool_call.get("arguments", {})
                    tool_call_id = tool_call.get("id") or tool_name

                    yield {
                        "type": "tool_call",
                        "name": tool_name,
                        "arguments": tool_args,
                        "tool_call_id": tool_call_id,
                    }

                    if tool_name not in tool_registry.get_all_tool_names() and tool_name not in self._tool_registry:
                        error_msg = f"Unknown tool: {tool_name}"
                        tool_result = f"Error: {error_msg}"
                        await self._add_tool_message(session_id, tool_name, tool_result)
                        llm_messages.append({
                            "role": "tool",
                            "content": tool_result,
                            "tool_call_id": tool_call_id,
                        })
                        yield {
                            "type": "tool_result",
                            "tool": tool_name,
                            "result": tool_result,
                            "tool_call_id": tool_call_id,
                        }
                        continue

                    # Execute tool
                    try:
                        tool_result = await self._execute_tool(tool_name, tool_args)
                    except Exception as e:
                        tool_result = f"Error executing {tool_name}: {str(e)}"
                        log.error("tool_execution_error tool=%s error=%s", tool_name, e)

                    # Summarize long tool results
                    if len(tool_result) > 2000:
                        tool_result = self._summarize_result(tool_name, tool_result)

                    # Save tool message
                    await self._add_tool_message(session_id, tool_name, tool_result)

                    # Add to LLM context
                    llm_messages.append({
                        "role": "tool",
                        "content": tool_result,
                        "tool_call_id": tool_call_id,
                    })
                    yield {
                        "type": "tool_result",
                        "tool": tool_name,
                        "result": tool_result,
                        "tool_call_id": tool_call_id,
                    }

            except asyncio.CancelledError:
                log.info("chat_cancelled session_id=%s", session_id)
                raise

        # Save assistant message to DB
        if accumulated_response:
            await self.db.add_message(
                message_id=str(uuid.uuid4()),
                session_id=session_id,
                role="assistant",
                content=accumulated_response,
            )

    async def _call_llm_stream(
        self,
        model: str,
        messages: list[dict],
    ) -> AsyncGenerator[str | dict[str, Any], None]:
        """Call LLM API and yield streaming response chunks."""
        headers = {
            "Authorization": f"Bearer {self.config.llm.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "temperature": self.config.llm.temperature,
            "max_tokens": self.config.llm.max_tokens,
            "tools": openai_tool_schemas(),
        }

        timeout = aiohttp.ClientTimeout(total=self.config.llm.timeout)

        tool_call_parts: dict[int, dict[str, Any]] = {}

        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    f"{self.config.llm.api_base}/chat/completions",
                    headers=headers,
                    json=payload,
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        log.error("llm_api_error status=%s error=%s", response.status, error_text)
                        yield f"\n[LLM API Error: {response.status}]\n"
                        return

                    async for line in response.content:
                        line = line.decode("utf-8").strip()
                        if not line or line == "data: [DONE]":
                            continue

                        if line.startswith("data: "):
                            line = line[6:]

                        try:
                            data = json.loads(line)
                        except json.JSONDecodeError:
                            continue

                        # Extract content delta
                        choices = data.get("choices", [])
                        if choices:
                            delta = choices[0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                yield {"type": "content", "content": content}

                            for raw_call in delta.get("tool_calls") or []:
                                index = int(raw_call.get("index", len(tool_call_parts)))
                                current = tool_call_parts.setdefault(
                                    index,
                                    {
                                        "id": raw_call.get("id") or f"tool-{index}",
                                        "name": "",
                                        "arguments": "",
                                    },
                                )
                                if raw_call.get("id"):
                                    current["id"] = raw_call["id"]
                                function = raw_call.get("function") or {}
                                if function.get("name"):
                                    current["name"] = function["name"]
                                if "arguments" in function:
                                    current["arguments"] += function.get("arguments") or ""

                            # Check for finish
                            finish_reason = choices[0].get("finish_reason", "")
                            if finish_reason:
                                if tool_call_parts:
                                    yield {
                                        "type": "tool_calls",
                                        "tool_calls": [
                                            {
                                                "id": part.get("id"),
                                                "name": part.get("name"),
                                                "arguments": part.get("arguments", "{}"),
                                            }
                                            for _, part in sorted(tool_call_parts.items())
                                            if part.get("name")
                                        ],
                                    }
                                break

        except aiohttp.ClientError as e:
            log.error("llm_connection_error error=%s", e)
            yield f"\n[Connection Error: {str(e)}]\n"

    def _extract_tool_calls(self, text: str) -> list[dict]:
        """Extract tool calls from LLM response text."""
        tool_calls = []

        # Look for JSON tool call format
        # Pattern: ```json\n{...tool_call...}\n```
        json_pattern = r'```json\s*(\{.*?\})\s*```'
        matches = re.findall(json_pattern, text, re.DOTALL)

        for match in matches:
            try:
                data = json.loads(match)
                if "name" in data and "arguments" in data:
                    tool_calls.append(data)
                elif "tool" in data and "params" in data:
                    tool_calls.append({
                        "name": data["tool"],
                        "arguments": data["params"],
                    })
            except json.JSONDecodeError:
                continue

        # Also try to find tool_call blocks
        tool_block_pattern = r'<tool_call>\s*(\w+)\s*(\{.*?\})\s*</tool_call>'
        block_matches = re.findall(tool_block_pattern, text, re.DOTALL)
        for name, args_str in block_matches:
            try:
                args = json.loads(args_str)
                tool_calls.append({"name": name, "arguments": args})
            except json.JSONDecodeError:
                continue

        return tool_calls

    async def _execute_tool(self, tool_name: str, args: dict) -> str:
        """Execute a tool and return its result."""
        tool_func = self._tool_registry.get(tool_name)
        if not tool_func and tool_name in tool_registry.get_all_tool_names():
            result = await tool_registry.dispatch(tool_name, args)
            return json.dumps(result, ensure_ascii=False)
        if not tool_func:
            return f"Error: Unknown tool {tool_name}"

        try:
            result = await tool_func(**args)
            return str(result) if result is not None else "OK"
        except TypeError as e:
            # Wrong arguments
            return f"Error: Invalid arguments for {tool_name}: {e}"
        except Exception as e:
            log.error("tool_error tool=%s error=%s", tool_name, e)
            return f"Error: {tool_name} failed: {str(e)}"

    def _summarize_result(self, tool_name: str, result: str) -> str:
        """Summarize a long tool result for the LLM context."""
        if tool_name == "terminal":
            # For terminal, show last 50 lines + summary
            lines = result.split("\n")
            if len(lines) > 50:
                return (
                    f"[Output truncated - {len(lines)} lines]\n"
                    f"Last 20 lines:\n"
                    + "\n".join(lines[-20:])
                )
        elif tool_name == "search_files":
            # For search, limit matches
            lines = result.split("\n")
            if len(lines) > 100:
                return (
                    f"[{len(lines)} matching lines - showing first 50]\n"
                    + "\n".join(lines[:50])
                )
        elif tool_name == "read_file":
            # For read_file, note truncation
            if len(result) > 2000:
                return result[:2000] + f"\n[Truncated - {len(result)} total chars]"
        return result

    async def _add_tool_message(
        self, session_id: str, tool_name: str, content: str
    ) -> None:
        """Add a tool result message to the database."""
        await self.db.add_message(
            message_id=str(uuid.uuid4()),
            session_id=session_id,
            role="tool",
            content=content,
            tool_name=tool_name,
        )

    # ─── Workspace Context ───────────────────────────────────────────────────

    async def _load_workspace_context(self) -> dict[str, str]:
        """Load workspace markdown files for context."""
        workspace = self.config.workspace_path
        context = {}

        for filename in ["IDENTITY.md", "SOUL.md", "AGENTS.md", "MEMORY.md"]:
            path = workspace / filename
            if path.exists():
                try:
                    context[filename] = path.read_text()
                except Exception as e:
                    log.warning("failed_to_read_workspace_file file=%s error=%s", filename, e)

        return context

    def _build_system_prompt(self, workspace_context: dict[str, str]) -> str:
        """Build the system prompt from workspace files and built-in skills."""
        try:
            return PromptBuilder(
                workspace_path=self.config.workspace_path,
                skills_path=self.config.skills_path,
            ).build(
                tool_definitions=openai_tool_schemas(),
                model=self.config.llm.default_model,
                extra_context=workspace_context,
            )
        except Exception as exc:
            log.warning("prompt_builder_fallback error=%s", exc)

        parts = [
            "You are Aegis, a personal AI agent running on the user's machine.",
            "You have a persistent identity, long-term memory, and can use tools to act.",
            "",
        ]

        # Add identity
        if "IDENTITY.md" in workspace_context:
            parts.append("## Your Identity")
            parts.append(workspace_context["IDENTITY.md"])
            parts.append("")

        # Add values
        if "SOUL.md" in workspace_context:
            parts.append("## Your Values")
            parts.append(workspace_context["SOUL.md"])
            parts.append("")

        # Add user profile if available
        user_path = self.config.workspace_path / "USER.md"
        if user_path.exists():
            try:
                parts.append("## User Profile")
                parts.append(user_path.read_text())
                parts.append("")
            except Exception:
                pass

        # Add safety policy reference
        if "AGENTS.md" in workspace_context:
            parts.append("## Safety Policy")
            parts.append("Review AGENTS.md for command safety classification.")
            parts.append("")

        # Add built-in skills
        parts.append("## Built-in Skills Reference")
        for skill_name, skill_content in BUILTIN_SKILLS.items():
            parts.append(f"\n### {skill_name}\n{skill_content}")

        # Add tool descriptions
        parts.append("\n## Available Tools")
        for schema in TOOL_SCHEMAS:
            parts.append(f"\n**{schema['name']}**: {schema['description']}")

        # Add guidelines
        parts.extend([
            "",
            "## Guidelines",
            "- Be direct and efficient. No filler phrases.",
            "- Show your reasoning for complex tasks.",
            "- Prefer reading files to asking questions.",
            "- Safety first: dangerous commands always block.",
            "- Use tools when they help accomplish the user's goal.",
            "- When using tools, provide context on what you're doing.",
            "- Summarize long outputs when they exceed 2000 characters.",
        ])

        return "\n".join(parts)

    # ─── Tool Implementations ────────────────────────────────────────────────

    async def _tool_terminal(self, command: str, workdir: str | None = None) -> str:
        """Execute a shell command."""
        cwd = workdir or str(Path.cwd())
        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=300,
            )
            output = result.stdout
            if result.stderr:
                output += "\n[stderr]\n" + result.stderr
            if result.returncode != 0:
                output += f"\n[Exit code: {result.returncode}]"
            return output or "[No output]"
        except subprocess.TimeoutExpired:
            return "[Command timed out after 300 seconds]"
        except Exception as e:
            return f"[Error: {str(e)}]"

    async def _tool_read_file(
        self, path: str, offset: int = 1, limit: int | None = None
    ) -> str:
        """Read a file with optional pagination."""
        file_path = Path(path).expanduser()
        if not file_path.exists():
            return f"[File not found: {path}]"

        try:
            lines = file_path.read_text().split("\n")
            start = max(0, offset - 1)
            end = len(lines) if limit is None else min(start + limit, len(lines))

            if offset > len(lines):
                return f"[File has {len(lines)} lines, offset {offset} is out of range]"

            content = "\n".join(lines[start:end])
            if end < len(lines):
                content += f"\n[... {len(lines) - end} more lines]"
            return content
        except Exception as e:
            return f"[Error reading {path}: {e}]"

    async def _tool_write_file(self, path: str, content: str) -> str:
        """Write content to a file."""
        file_path = Path(path).expanduser()
        try:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(content)
            return f"[Wrote {len(content)} bytes to {path}]"
        except Exception as e:
            return f"[Error writing {path}: {e}]"

    async def _tool_patch(
        self, path: str, old_string: str, new_string: str
    ) -> str:
        """Apply a find-and-replace edit to a file."""
        file_path = Path(path).expanduser()
        if not file_path.exists():
            return f"[File not found: {path}]"

        try:
            content = file_path.read_text()

            # Handle fuzzy matching - find the best match
            if old_string not in content:
                # Try with normalized whitespace
                normalized = re.sub(r'\s+', ' ', old_string)
                lines = content.split('\n')
                best_match_idx = -1
                best_score = 0

                for i, line in enumerate(lines):
                    norm_line = re.sub(r'\s+', ' ', line)
                    score = 0
                    for j, (c1, c2) in enumerate(zip(norm_line, normalized)):
                        if c1 == c2:
                            score += 1
                        else:
                            break
                    if score > best_score and score > len(normalized) * 0.7:
                        best_match_idx = i
                        best_score = score

                if best_match_idx >= 0:
                    # Replace the matched line
                    orig_lines = content.split('\n')
                    orig_lines[best_match_idx] = new_string
                    content = '\n'.join(orig_lines)
                else:
                    return f"[old_string not found in {path}]"
            else:
                content = content.replace(old_string, new_string, 1)

            file_path.write_text(content)
            return f"[Patched {path}]"
        except Exception as e:
            return f"[Error patching {path}: {e}]"

    async def _tool_search_files(
        self, pattern: str, path: str | None = None
    ) -> str:
        """Search for a regex pattern in files."""
        search_path = Path(path or ".").expanduser()
        if not search_path.exists():
            return f"[Path not found: {path}]"

        matches = []
        try:
            for root, dirs, files in search_path.walk():
                # Skip hidden dirs and common exclusions
                dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('node_modules', '__pycache__', '.git')]

                for file_path in files:
                    if file_path.startswith('.'):
                        continue
                    full_path = root / file_path
                    try:
                        content = full_path.read_text(errors='ignore')
                        for i, line in enumerate(content.split('\n'), 1):
                            if re.search(pattern, line):
                                matches.append(f"{full_path}:{i}: {line.rstrip()}")
                    except Exception:
                        pass
        except Exception as e:
            return f"[Error searching: {e}]"

        if not matches:
            return "[No matches found]"

        result = "\n".join(matches[:200])
        if len(matches) > 200:
            result += f"\n[... {len(matches) - 200} more matches]"
        return result

    async def _tool_browser_navigate(self, url: str) -> str:
        """Navigate browser to URL."""
        self._browser_session["url"] = url
        return f"[Navigating to {url}...]\nNote: Browser automation requires browser backend to be running."

    async def _tool_browser_snapshot(self) -> str:
        """Get current browser page snapshot."""
        url = self._browser_session.get("url", "about:blank")
        return f"[Browser at {url}]\nBrowser snapshot not available - no active browser session."

    async def _tool_browser_click(self, ref: str) -> str:
        """Click element in browser."""
        return f"[Would click: {ref}]\nBrowser automation requires browser backend."

    async def _tool_browser_type(self, ref: str, text: str) -> str:
        """Type into browser element."""
        return f"[Would type '{text}' into: {ref}]\nBrowser automation requires browser backend."

    async def _tool_browser_scroll(self, direction: str) -> str:
        """Scroll browser page."""
        return f"[Would scroll: {direction}]\nBrowser automation requires browser backend."

    async def _tool_browser_press(self, key: str) -> str:
        """Press keyboard key in browser."""
        return f"[Would press: {key}]\nBrowser automation requires browser backend."

    async def _tool_memory_search(self, query: str) -> str:
        """Search agent memory."""
        try:
            results = await self.db.memory_search(query)
            if not results:
                return f"[No memory results for: {query}]"

            output = []
            for r in results[:10]:
                output.append(f"## {r.key}")
                output.append(r.value[:500])
                if len(r.value) > 500:
                    output.append("[truncated]")
                output.append("")

            return "\n".join(output) if output else f"[No memory results for: {query}]"
        except Exception as e:
            return f"[Memory search error: {e}]"

    async def _tool_memory_save(self, content: str, target: str | None = None) -> str:
        """Save to agent memory."""
        try:
            key = target or f"memory.{datetime.now(timezone.utc).date().isoformat()}.{uuid.uuid4().hex[:8]}"
            await self.db.memory_write(key, content, source="agent")
            await self.db.memory_log_event(key, "write")
            return f"[Saved to memory: {key}]"
        except Exception as e:
            return f"[Memory save error: {e}]"

    async def _tool_delegate_task(self, goal: str, context: str | None = None) -> str:
        """Delegate task to subagent."""
        # In a full implementation, this would spawn a subagent
        # For now, return a placeholder
        task_id = str(uuid.uuid4())[:8]
        return f"[Task delegated to subagent: {task_id}]\nGoal: {goal}\nContext: {context or 'None'}\nNote: Subagent spawning not yet implemented."

    async def _tool_cronjob_create(
        self, prompt: str, schedule: str, name: str | None = None
    ) -> str:
        """Create a scheduled cronjob."""
        job_name = name or f"job_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        # In a full implementation, this would create an actual cronjob
        return f"[Would create cronjob: {job_name}]\nSchedule: {schedule}\nPrompt: {prompt[:100]}...\nNote: Cronjob scheduling not yet implemented."

    async def _tool_skill_list(self) -> str:
        """List all available skills."""
        try:
            skills = await self.db.skill_list()
            output = ["## Available Skills", ""]

            # Built-in skills
            output.append("### Built-in Skills")
            for skill_name in BUILTIN_SKILLS:
                output.append(f"- {skill_name}")

            # User skills
            if skills:
                output.append("\n### User Skills")
                for s in skills:
                    output.append(f"- **{s.name}** ({s.id}): {s.description or 'No description'}")

            return "\n".join(output)
        except Exception as e:
            return f"[Error listing skills: {e}]"

    async def _tool_skill_load(self, name: str) -> str:
        """Load a skill's content."""
        # Check built-in skills first
        if name in BUILTIN_SKILLS:
            return BUILTIN_SKILLS[name]

        # Check database skills
        try:
            skill = await self.db.skill_get(name)
            if skill:
                files = await self.db.skill_get_files(skill.id)
                if files:
                    return files[0].get("content", "Skill has no content")
                return f"Skill '{name}' found but has no content"
            return f"[Skill not found: {name}]"
        except Exception as e:
            return f"[Error loading skill: {e}]"

    async def _tool_skill_view(self, name: str | None = None, skill_id: str | None = None) -> str:
        """View a skill using either Hermes-style name or Aegis skill id."""
        return await self._tool_skill_load(skill_id or name or "")

    async def _tool_skill_manage(
        self,
        action: str = "create",
        skill_id: str | None = None,
        name: str | None = None,
        description: str | None = None,
        content: str | None = None,
        triggers: list[str] | None = None,
    ) -> str:
        """Create, patch, or delete a database-backed skill."""
        try:
            sid = skill_id or (name or "skill").lower().replace(" ", "-")
            if action == "delete":
                deleted = await self.db.skill_delete(sid)
                return f"[Deleted skill: {sid}]" if deleted else f"[Skill not found: {sid}]"
            existing = await self.db.skill_get(sid)
            if not existing:
                await self.db.skill_create(
                    skill_id=sid,
                    name=name or sid,
                    description=description,
                    triggers=triggers or [],
                    source="agent_created",
                )
            if content is not None:
                await self.db.skill_save_files(
                    sid,
                    [{"path": "SKILL.md", "content": content, "file_order": 0}],
                )
            return f"[Skill {action}: {sid}]"
        except Exception as e:
            return f"[Skill manage error: {e}]"

    async def _tool_send_message(self, target: str, message: str) -> str:
        """Send a message to a target."""
        # Placeholder - actual implementation would use messaging adapters
        return f"[Would send to {target}]: {message}\nNote: Messaging not yet implemented."

    async def _tool_todo_list(self) -> str:
        """List all todos."""
        try:
            memory = await self.db.memory_read("todos")
            if memory:
                return f"## Todo List\n\n{memory.value}"
            return "## Todo List\n\nNo todos found."
        except Exception:
            return "## Todo List\n\nNo todos found."

    async def _tool_todo_write(self, todos: list[dict]) -> str:
        """Write/update todo list."""
        try:
            content = "## Todo List\n\n"
            for todo in todos:
                status = "✅" if todo.get("done") else "⬜"
                content += f"- {status} {todo.get('content', '')}\n"

            await self.db.memory_write("todos", content, source="agent")
            return f"[Updated todo list with {len(todos)} items]"
        except Exception as e:
            return f"[Error writing todos: {e}]"

    async def _tool_session_search(self, query: str, limit: int = 10) -> str:
        """Search recent session messages."""
        try:
            sessions = await self.db.list_sessions(limit=50)
            hits: list[str] = []
            needle = query.lower()
            for session in sessions:
                messages = await self.db.get_messages(session.id, limit=100)
                for message in messages:
                    if needle in message.content.lower():
                        hits.append(
                            f"## {session.id} / {message.role}\n"
                            f"{message.content[:700]}"
                        )
                        if len(hits) >= limit:
                            return "\n\n".join(hits)
            if hits:
                return "\n\n".join(hits)
            return f"[No session results for: {query}]"
        except Exception as e:
            return f"[Session search error: {e}]"

    # ─── Session Management ──────────────────────────────────────────────────

    def interrupt(self, session_id: str) -> None:
        """
        Interrupt the current conversation for a session.
        Sets an event that the chat loop checks during execution.
        """
        log.info("interrupt_requested session_id=%s", session_id)
        if session_id not in self._interrupt_events:
            self._interrupt_events[session_id] = asyncio.Event()
        self._interrupt_events[session_id].set()

    # ─── State ───────────────────────────────────────────────────────────────

    def get_state(self) -> dict:
        """Return agent state for debugging/UI."""
        return {
            "workspace_path": str(self.config.workspace_path),
            "tools_count": len(tool_registry.get_all_tool_names()),
            "interrupt_pending": list(self._interrupt_events.keys()),
        }
