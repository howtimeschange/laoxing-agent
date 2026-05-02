# Aegis — Personal AI Agent System

> **Version:** 0.1.0  
> **Date:** 2026-05-02  
> **Status:** Fresh design, no legacy constraints  
> **Philosophy:** "Reliable, transparent, yours."

---

## 1. Vision

Aegis is a personal AI agent that lives permanently on your machine. It is not a SaaS product you log into — it is a service that runs on your hardware, knows your data, and improves from experience.

The core promise:

- **Reliable.** The agent never loses context. Memory is stored in a real database, not markdown files that can get corrupted or lost.
- **Transparent.** Every decision the agent makes — every tool call, every memory access, every external action — is logged and queryable.
- **Yours.** The agent's workspace is readable and editable as plain files. You can open `~/.aegis/workspace/MEMORY.md` in any editor and see exactly what it knows.
- **Low friction.** From install to first meaningful conversation in under 5 minutes.
- **Extensible.** Skills are just scripts with metadata. The agent learns by saving solved problems as reusable procedures.

The name "Aegis" comes from the Greek shield of Zeus — protection, intelligence, presence. The agent shields you from cognitive overhead while operating as an intelligent extension of your own mind.

---

## 2. Design Principles

### 2.1 Architecture Principles

**A. Separation of concerns is non-negotiable.**
The system is divided into three independently deployable layers:

```
┌──────────────────────────────────────┐
│           Clients (React)             │  ← UI only, no business logic
└──────────────────┬───────────────────┘
                   │ HTTP/SSE
┌──────────────────▼───────────────────┐
│         Gateway (Python)               │  ← Transport, auth, routing
└──────────────────┬───────────────────┘
                   │ JSON-RPC / Internal
┌──────────────────▼───────────────────┐
│        Agent Daemon (Python)           │  ← The brain: memory, skills, tools
└──────────────────────────────────────┘
```

**B. The daemon is the source of truth.**
The gateway is a stateless translator. The agent daemon holds all state: conversation history, memory, skills, personality. Clients are disposable — if you lose your phone, the agent on your macmini is unaffected.

**C. No shared state between layers.**
Gateway has no SQLite. Clients have no local database. Everything flows through the daemon.

**D. Fail loudly, recover gracefully.**
If the daemon crashes, the gateway detects it and reports to clients. If a tool fails, the agent reports the error with context and continues. Nothing silently fails.

### 2.2 User-Facing Principles

**E. The agent has a persistent identity.**
It has a name, a personality defined in plain text, and a memory that survives restarts. Not a stateless API — a continuous presence.

**F. Memory is two-tier: searchable database + readable files.**
The daemon stores everything in SQLite for reliability and speed. But users can read/edit `.md` files directly — every database record has a corresponding file export.

**G. Safety is built-in, not bolted-on.**
Dangerous commands are classified and either blocked or logged. The user defines their own safety rules. The agent never surprises with destructive actions.

**H. The agent is proactive, not just reactive.**
Heartbeat monitoring runs in the background. The agent checks email, calendar, weather — and notifies when something matters.

---

## 3. Architecture

### 3.1 System Overview

```
┌──────────────────────────────────────────────────────────────────┐
│                          macmini                                  │
│                                                                  │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │                    Aegis Daemon                             │ │
│  │  Python 3.11 — asyncio                                      │ │
│  │  • Agent runtime (conversation loop, tool dispatch)        │ │
│  │  • Memory engine (SQLite + file sync)                      │ │
│  │  • Skill executor                                           │ │
│  │  • Heartbeat scheduler                                      │ │
│  │  • Safety policy engine                                     │ │
│  │  Listens on: ~/.aegis/aegis.sock (Unix domain socket)      │ │
│  └────────────────────────┬───────────────────────────────────┘ │
│                           │ JSON-RPC over UDS                    │
│  ┌────────────────────────▼───────────────────────────────────┐ │
│  │                   Aegis Gateway                              │ │
│  │  Python 3.11 — FastAPI + uvicorn                           │ │
│  │  • REST API (workspace, memory, skills, sessions)          │ │
│  │  • SSE streaming (agent output, heartbeat events)           │ │
│  │  • WebSocket (bidirectional, for future real-time)         │ │
│  │  • Multi-platform adapters (Telegram, Feishu, Discord)   │ │
│  │  • Auth (token validation, per-channel binding)             │ │
│  │  Listens on: 127.0.0.1:18792 (local only)                 │ │
│  └────────────────────────┬───────────────────────────────────┘ │
│                           │ HTTP/SSE                             │
│  ┌────────────────────────▼───────────────────────────────────┐ │
│  │                     Clients                                 │ │
│  │  • Web (React, served locally)                             │ │
│  │  • Tauri Desktop (macOS/Windows)                           │ │
│  │  • Capacitor Mobile (iOS/Android)                          │ │
│  │  • CLI (terminal)                                          │ │
│  └────────────────────────────────────────────────────────────┘ │
│                                                                  │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │                    Local Storage                           │ │
│  │  ~/.aegis/                                                │ │
│  │  ├── aegis.db (SQLite) — sessions, memory, skills, logs  │ │
│  │  ├── workspace/ (markdown files — user-readable exports)  │ │
│  │  ├── skills/ (skill packages)                             │ │
│  │  ├── sessions/ (archived transcripts)                     │ │
│  │  ├── logs/ (daemon.log, audit.log)                       │ │
│  │  └── config.yaml (configuration)                          │ │
│  └────────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────┘
                                            │
                          Remote access via  │
                          Tailscale Funnel   │
                                            ▼
                                    ┌──────────────┐
                                    │ Mobile (LTE) │
                                    │ Tailscale    │
                                    │ VPN          │
                                    └──────────────┘
```

### 3.2 Communication Protocols

#### Between Gateway and Daemon: JSON-RPC over Unix Domain Socket

The daemon exposes a JSON-RPC 2.0 interface via a Unix domain socket (`~/.aegis/aegis.sock`).

```python
# Daemon RPC methods:
# agent.chat(message, session_id, context) → stream events
# agent.interrupt(session_id) → stop current run
# agent.get_state() → daemon health + stats
# memory.query(query) → search memory
# memory.write(key, value) → store memory
# skills.list() → installed skills
# skills.invoke(skill_id, params) → run skill
# heartbeat.trigger() → run heartbeat now
```

#### Between Gateway and Clients: REST + SSE

The gateway translates JSON-RPC to REST for clients:

```
Client → Gateway (HTTP POST /v1/chat)
  → Gateway → Daemon (JSON-RPC agent.chat)
    → Daemon → Gateway (SSE events: thinking, tool_call, tool_result, response)
      → Gateway → Client (SSE stream)
```

SSE event types:
```
event: message        → streaming text delta
event: thinking       → internal reasoning
event: tool_start     → tool call started
event: tool_end       → tool call completed
event: tool_error     → tool call failed
event: heartbeat     → heartbeat notification
event: done           → conversation ended
event: error          → error occurred
```

#### Between Gateway and Messaging Platforms

Each platform (Telegram, Feishu, Discord) is an adapter that:
1. Receives inbound messages from the platform
2. Normalizes them to internal message format
3. Sends to daemon via JSON-RPC
4. Receives streaming response events
5. Sends response back via platform API

Platform adapters are isolated — if Telegram breaks, Feishu keeps working.

---

## 4. Daemon Architecture

### 4.1 Agent Runtime

The daemon runs a single asyncio event loop. It receives chat requests, manages the conversation context, dispatches tool calls, and streams events back through the gateway.

```
DaemonRequest
├── method: "chat" | "interrupt" | "get_state"
├── params: { message, session_id, channel, user_id, ... }
└── id: request_id

DaemonResponse (async event stream)
├── event: "thinking" | "message" | "tool_start" | "tool_end" | ...
├── data: { ... }
└── request_id: original request ID
```

### 4.2 Memory Engine

Two-tier storage:

**Tier 1: SQLite (authoritative)**
```sql
-- Conversations
CREATE TABLE sessions (
    id TEXT PRIMARY KEY,
    channel TEXT NOT NULL,        -- 'cli', 'telegram', 'feishu'
    user_id TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    model TEXT NOT NULL,
    system_prompt TEXT,
    metadata JSON                -- channel-specific data
);

CREATE TABLE messages (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    role TEXT NOT NULL,          -- 'user' | 'assistant' | 'tool'
    content TEXT NOT NULL,
    tool_name TEXT,              -- if role='tool'
    created_at INTEGER NOT NULL
);

CREATE INDEX idx_messages_session ON messages(session_id);

-- Memory (key-value with timestamps)
CREATE TABLE memory (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at INTEGER NOT NULL,
    source TEXT NOT NULL,        -- 'user' | 'agent' | 'refine'
    tags JSON                    -- for search
);

-- Memory events (append-only log for audit)
CREATE TABLE memory_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL,
    action TEXT NOT NULL,        -- 'read' | 'write' | 'delete' | 'search'
    value_preview TEXT,         -- first 200 chars
    timestamp INTEGER NOT NULL,
    session_id TEXT REFERENCES sessions(id)
);

-- Skills
CREATE TABLE skills (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    triggers JSON NOT NULL,      -- keywords or patterns
    created_at INTEGER NOT NULL,
    last_used_at INTEGER,
    source TEXT NOT NULL         -- 'built_in' | 'user_created' | 'installed'
);

CREATE TABLE skill_files (
    skill_id TEXT NOT NULL REFERENCES skills(id),
    path TEXT NOT NULL,
    content TEXT NOT NULL,
    file_order INTEGER NOT NULL
);

-- Safety audit log
CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT REFERENCES sessions(id),
    timestamp INTEGER NOT NULL,
    level TEXT NOT NULL,         -- 'green' | 'yellow' | 'red'
    command TEXT NOT NULL,
    pattern_matched TEXT,
    action TEXT NOT NULL,        -- 'executed' | 'blocked' | 'logged'
    result TEXT,
    user_override BOOLEAN DEFAULT FALSE
);

-- Heartbeat state
CREATE TABLE heartbeat_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at INTEGER NOT NULL
);

-- Goals (Goal Mode)
CREATE TABLE goals (
    id TEXT PRIMARY KEY,              -- "G-001", "G-002"
    title TEXT NOT NULL,
    goal_text TEXT NOT NULL,          -- Full goal description
    criteria JSON NOT NULL,           -- Array of criterion strings
    status TEXT NOT NULL,              -- 'active' | 'paused' | 'completed' | 'failed' | 'stopped'
    current_version TEXT NOT NULL,      -- "v0001", "v0002"
    subagent_count INTEGER DEFAULT 0,  -- Number of subagent restarts
    total_tokens INTEGER DEFAULT 0,    -- Running token total
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    completed_at INTEGER
);

CREATE TABLE goal_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_id TEXT NOT NULL REFERENCES goals(id),
    version TEXT NOT NULL,             -- "v0001", "v0002"
    specs_path TEXT NOT NULL,          -- Path to specs_vXXXX.md
    code_path TEXT NOT NULL,           -- Path to code_vXXXX/
    tests_path TEXT NOT NULL,          -- Path to tests_vXXXX/
    criteria_results JSON,             -- Per-criterion pass/fail results
    subagent_runs INTEGER DEFAULT 0,
    notes TEXT,
    created_at INTEGER NOT NULL
);

CREATE TABLE goal_checkpoints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_id TEXT NOT NULL REFERENCES goals(id),
    version TEXT NOT NULL,
    checkpoint_id TEXT NOT NULL,       -- "cp-001"
    description TEXT,
    artifact_path TEXT,               -- Path to saved state
    criteria_snapshot JSON,            -- Criteria state at this checkpoint
    created_at INTEGER NOT NULL
);

CREATE TABLE goal_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_id TEXT NOT NULL REFERENCES goals(id),
    event_type TEXT NOT NULL,         -- 'started' | 'subagent_restart' | 'criteria_check' | 'version_bump' | 'completed' | 'stopped'
    details JSON,                      -- Event-specific data
    created_at INTEGER NOT NULL
);

CREATE INDEX idx_goals_status ON goals(status);
CREATE INDEX idx_goal_versions_goal ON goal_versions(goal_id);
CREATE INDEX idx_goal_events_goal ON goal_events(goal_id);
```

**Tier 2: Markdown Files (user-readable exports)**
Every write to SQLite is mirrored to a corresponding `.md` file:

| SQLite table | File path |
|-------------|-----------|
| memory | `~/.aegis/workspace/MEMORY.md` |
| per-session messages | `~/.aegis/sessions/{session_id}.md` |
| audit_log | `~/.aegis/logs/audit.md` |
| heartbeat_state | `~/.aegis/workspace/heartbeat-state.json` |

The file sync is one-way: SQLite is always authoritative. On daemon startup, if files exist but SQLite is empty, the daemon imports from files (cold start recovery).

### 4.3 Skill System

Skills are directories with a `SKILL.md` manifest:

```
~/.aegis/skills/
└── polymarket-arb/
    ├── SKILL.md           # Manifest + instructions
    ├── references/        # API docs, examples
    │   └── polymarket-api.md
    └── scripts/           # Executable skill steps
        └── check-arbitrage.sh
```

`SKILL.md` format:
```markdown
---
name: polymarket-arb
description: Monitor Polymarket for arbitrage opportunities
version: 1.0.0
triggers:
  - "polymarket"
  - "arbitrage"
  - "prediction market"
  - "check bets"
output_format: streaming   # vs "blocking"
---

# Polymarket Arbitrage Monitor

## When to Use
When the user asks about Polymarket markets, arbitrage opportunities,
or wants to check current prediction market prices.

## How It Works
1. Fetch active markets from Polymarket API
2. Look for overlapping markets with conflicting prices
3. Calculate Kelly criterion position sizes
4. Report any opportunities > 5% expected value

## Example
```
/skill polymarket-arb
```
or the agent auto-loads when user mentions "Polymarket".

## Notes
- Requires Polymarket API access (free tier)
- Only checks markets with > $10k volume
- Reports max position size based on Kelly k=0.25
```

**Skill auto-save:** After any conversation where the agent solved a non-trivial problem (>5 tool calls, >10 minutes), it prompts the user: "Save this as a skill?" If yes, the agent generates the SKILL.md automatically from the conversation context.

### 4.4 Safety Policy Engine

Safety rules are defined in `~/.aegis/workspace/AGENTS.md`:

```markdown
# AGENTS.md — Safety Policy

## Red Tier (BLOCK — always confirm)
- `rm -rf /`, `rm -rf ~`, `rm -rf /*`
- `dd if=`, `mkfs`, `wipefs`
- `> /etc/passwd`, `> /etc/shadow`
- `curl ... | sh`, `eval $(curl ...)`
- Any command with embedded API keys sent to unknown hosts
- `git push --force` to main/master
- SQL `DROP DATABASE` without confirmation

## Yellow Tier (EXECUTE + LOG)
- `sudo` any command
- `pip install`, `npm install -g`, `apt install`
- `docker run`, `docker-compose up`
- `systemctl`, `crontab -e`
- `kill -9`, `pkill`
- `git reset --hard`
- `curl` to unknown external endpoints
- `chmod -R 777`, `chmod 666`

## Audit Log
Every yellow tier execution is logged with:
- Timestamp
- Command executed
- Reason (why it was needed)
- Result (success/failure)
- Session context

Log location: `~/.aegis/logs/audit.db` (SQLite) + `~/.aegis/logs/audit.md`
```

The safety engine evaluates every shell command before execution. Red → block and require explicit user approval. Yellow → execute and append to audit log. Green → execute freely.

### 4.5 Heartbeat System

Heartbeat is an asyncio background task that runs on an interval (default: 30 minutes).

```python
class Heartbeat:
    def __init__(self, interval_minutes: int = 30):
        self.interval = timedelta(minutes=interval_minutes)
        self.checks = [
            EmailCheck(),       # Urgent unread emails?
            CalendarCheck(),    # Events in next 2 hours?
            WeatherCheck(),     # Weather affecting plans?
        ]

    async def run(self) -> list[HeartbeatNotification]:
        notifications = []
        for check in self.checks:
            result = await check.execute()
            if result.should_notify:
                notifications.append(result)
            await self.save_state(check, result)
        return notifications
```

Checks are configured in `~/.aegis/workspace/HEARTBEAT.md`:

```markdown
# HEARTBEAT.md — Ambient Monitoring Configuration

## Interval
Every 30 minutes of idle time.

## Checks
- [x] **Email** — Urgent unread? Flag if from key contacts or has urgency markers.
- [x] **Calendar** — Event within 15 minutes? Notify with 5-min warning.
- [x] **Weather** — Rain or extreme temps (>35°C / <-5°C)? Warn if user has outdoor plans.

## Quiet Hours
Don't send non-critical notifications between 23:00 and 07:00.

## Notification Rules
- **Urgent**: Immediate push notification
- **Routine**: Batch and deliver at next user interaction
- **Max frequency**: 1 notification batch per hour
```

### 4.5 Goal Mode (Goal-Driven Architecture)

> **Source:** Inspired by [Goal-Driven](https://github.com/lidangzzz/goal-driven) by lidangzzz  
> **What it adds:** A second operating mode that enables autonomous, long-running (100+ hour) goal pursuit with automatic verification.

#### 4.5.1 Why Two Modes?

Aegis supports **two fundamentally different interaction paradigms**:

| | Chat Mode | Goal Mode |
|---|---|---|
| **Trigger** | User sends a message | User defines a Goal + Criteria |
| **Operation** | Reactive, turn-by-turn | Autonomous loop, no user input needed |
| **Duration** | Seconds to minutes | Hours to days |
| **Use case** | Q&A, coding, research | Build a compiler, prove theorems, implement a DB |
| **User role** | Active participant | Observer / final approver |

Chat Mode covers 90% of daily use. Goal Mode is for the hard problems that require sustained effort.

#### 4.5.2 Core Concepts (from Goal-Driven)

```
┌─────────────────────────────────────────────────────────────┐
│                     Master Agent (Aegis)                    │
│  • Owns the Goal and Criteria                                │
│  • Spawns/restarts Subagent                                 │
│  • Evaluates output against Criteria every check interval    │
│  • Decides: continue / restart / stop                       │
│  • Is YOU — the user. Aegis serves your judgment.          │
└──────────────────────┬──────────────────────────────────────┘
                       │ creates & monitors
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                     Subagent (Worker)                       │
│  • Receives the Goal as its only instruction               │
│  • Breaks Goal into sub-tasks                              │
│  • Uses all tools (read, write, search, terminal, etc.)    │
│  • Writes artifacts to disk                                 │
│  • Reports progress to Master                               │
│  • If criteria met → declares success                       │
│  • If stuck → goes inactive, Master detects & restarts     │
└─────────────────────────────────────────────────────────────┘
```

**The loop (pseudocode from Goal-Driven):**
```
create a subagent to complete the goal

while (criteria are not met) {
    check the activity of the subagent every N minutes
    if (the subagent is inactive or declares that it has reached the goal) {
        check if the current goal is reached and verify the status
        if (criteria are not met) {
            restart a new subagent with the same name to replace the inactive subagent
        }
        else {
            stop all subagents and end the process
        }
    }
}
```

#### 4.5.3 Goal Definition

Goals live in `~/.aegis/workspace/GOALS.md`:

```markdown
# GOALS.md — Active and Past Goals

> Each goal is a project. Track progress, criteria, and artifacts here.

## Active Goals

### G-001: Build a TypeScript compiler in C++
**Status:** 🔄 In Progress
**Started:** 2026-05-01
**Subagent runs:** 47
**Total time:** ~32 hours

**Goal:**
Write a TypeScript compiler in C++ that correctly transpiles TypeScript into JavaScript,
including complete documentation and unit tests.

**Criteria for success:**
- [ ] TypeScript compiler successfully compiles 2,000 test case files
- [ ] Generated JavaScript output matches official tsc output on Node.js
- [ ] All core TS syntax features covered (types, interfaces, generics, enums)
- [ ] Compiler builds with CMake on macOS/Linux/Windows
- [ ] Documentation generated with Doxygen

**Current version:** specs_v0003.md, code_v0003
**Progress notes:**
- v0001: Basic lexer + parser, 200 test cases pass
- v0002: Added type checker, 800 test cases pass
- v0003: Code generation, in progress...
```

#### 4.5.4 How Criteria Work

Criteria are **observable, verifiable conditions**. They come in three types:

| Type | Example | Verification |
|------|---------|-------------|
| **Test-based** | "2,000 TS test cases compile" | Run the test suite, check pass rate |
| **Output-diff** | "Output matches official tsc" | Run both compilers, diff results |
| **Structural** | "All core TS features covered" | LLM evaluates feature coverage |
| **Build-based** | "Compiles on 3 platforms" | CI/CD or manual build on each OS |

The Master Agent evaluates Criteria **automatically** on each check interval using verification tools (test runners, diff commands, build scripts).

#### 4.5.5 Subagent Persistence

Goal-Driven's killer feature: **subagents that work for 100+ hours**. Key mechanisms:

1. **Disk-backed state**: Every subagent write goes to disk immediately. No state in memory.
2. **Artifact versioning**: Each major milestone is tagged (v0001, v0002...). Previous versions preserved.
3. **Recovery on restart**: If Aegis daemon crashes, on restart it reads GOALS.md, finds active goals, resumes.
4. **Token budget awareness**: The Master Agent tracks token consumption and warns if approaching limits.
5. **No context pollution**: Each subagent run starts with a clean context (goal + criteria + current state), not accumulated conversation history.

#### 4.5.6 Goal Mode User Experience

```
User: "I want to build a SQLite clone in Rust"

Aegis: "Great goal. Let me help you define the success criteria.
        This is important — the clearer the criteria, the better the outcome.

        Based on what you're describing, here's what I propose:

        ## Goal
        Write a SQLite-compatible database engine in Rust that passes the
        official SQLite test suite.

        ## Criteria
        1. All statements from sqllogictest pass (or explain why not)
        2. Compiles with `cargo build --release` on Linux/macOS/Windows
        3. Performance within 10x of SQLite on SELECT benchmark
        4. WAL mode implemented and functional
        5. FTS5 extension compiles (optional)

        Does this capture what you want? Any criteria to add or remove?"

User: "Looks good. Start it."

Aegis: "Starting Goal Mode. This will run autonomously.
        I'll check in every 5 minutes and report progress.
        You can interrupt anytime with 'stop goal'.

        [Goal G-002 started]
        Subagent active — working on v0001: core storage engine
        "
```

#### 4.5.7 Spec-Driven Development

Inspired by the [OnlySpecs](https://github.com/lidangzzz/sqlite-rust-by-OnlySpecs) project, each Goal can have a `specs_vXXXX.md` alongside `code_vXXXX`:

```
~/.aegis/goals/G-001/
├── GOAL.md              # Goal + Criteria definition
├── specs_v0001.md      # Initial specification
├── specs_v0002.md      # Updated after v0001 feedback
├── code_v0001/         # Implementation matching specs_v0001
├── code_v0002/         # Implementation matching specs_v0002
├── tests_v0001/        # Test cases
├── tests_v0002/
└── VERIFICATION.md     # How to verify each version
```

This creates a **traceable history**: every spec version maps to a code version, and criteria are verified against each version.

#### 4.5.8 Multi-Agent Architecture

For very complex goals, the Subagent can spawn its own sub-subagents:

```
Master Agent (Aegis)
└── Subagent (Worker)
    ├── Sub-subagent: Parser team
    ├── Sub-subagent: Type checker team
    └── Sub-subagent: Code generator team
```

Each level reports up. The Master Agent still owns the top-level Goal and Criteria.

#### 4.5.9 When to Use Goal Mode

Goal Mode is for problems that are:
- **Complex**: Takes >1 hour to solve
- **Verifiable**: Success can be objectively measured
- **Interruptible**: Can be paused/resumed without losing work
- **Not urgent**: Will run for hours/days unattended

Good fits: compilers, database engines, theorem provers, OS kernels, large refactors, comprehensive test suites.

Bad fits: "帮我写封邮件" (one-off tasks), real-time questions, anything requiring judgment calls.

#### 4.5.10 RPC Interface for Goals

```python
# Daemon RPC methods
goal_create(goal: str, criteria: list[str]) -> goal_id
goal_list() -> list[GoalSummary]
goal_status(goal_id: str) -> GoalDetail  # includes subagent state
goal_stop(goal_id: str, reason: str)
goal_eval(goal_id: str) -> EvaluationResult  # Master checks criteria
goal_subagent_output(goal_id: str) -> str  # Latest subagent report
```

---

## 5. Gateway Architecture

### 5.1 FastAPI Application

The gateway is a pure FastAPI application. No gateway-specific business logic — it only handles transport, auth, and routing.

```python
# gateway/main.py — simplified structure
app = FastAPI(title="Aegis Gateway")

# Middleware
app.add_middleware(CORSMMiddleware, allow_origins=["127.0.0.1"])
app.add_middleware(AuthMiddleware)        # Validates bearer token
app.add_middleware(RateLimitMiddleware)   # Per-IP rate limits

# Routes
app.include_router(chat_router)          # /v1/chat
app.include_router(workspace_router)      # /v1/workspace
app.include_router(memory_router)         # /v1/memory
app.include_router(skills_router)         # /v1/skills
app.include_router(sessions_router)       # /v1/sessions
app.include_router(heartbeat_router)      # /v1/heartbeat
app.include_router(audit_router)          # /v1/audit
app.include_router(platforms_router)      # /v1/platforms (webhook receivers)

# SSE streams
app.router.add_route("/v1/events/{session_id}", "GET", sse_stream)
app.router.add_route("/v1/events/global", "GET", sse_global_events)
```

### 5.2 REST API Endpoints

#### Chat
```
POST /v1/chat
Body: { "message": "...", "session_id": "optional" }
Response: 200 OK + SSE stream
          202 Accepted (async run)
```

#### Workspace Files
```
GET    /v1/workspace                     → list root
GET    /v1/workspace/{path}             → read file
PUT    /v1/workspace/{path}             → write file
DELETE /v1/workspace/{path}             → delete file
GET    /v1/workspace/{path}/meta        → file metadata
```

#### Memory
```
GET    /v1/memory                       → full memory dump
GET    /v1/memory/search?q=            → search memory
POST   /v1/memory                      → write memory entry
PUT    /v1/memory/{key}                → update memory entry
DELETE /v1/memory/{key}                → delete memory entry
POST   /v1/memory/refine               → trigger refinement
```

#### Sessions
```
GET    /v1/sessions                     → list sessions
GET    /v1/sessions/{id}               → session detail
DELETE /v1/sessions/{id}               → delete session
GET    /v1/sessions/search?q=          → search sessions
```

#### Skills
```
GET    /v1/skills                       → list skills
GET    /v1/skills/{id}                 → skill detail
POST   /v1/skills                      → create skill
DELETE /v1/skills/{id}                 → delete skill
POST   /v1/skills/{id}/run             → invoke skill
```

#### Heartbeat
```
GET    /v1/heartbeat                    → current state
POST   /v1/heartbeat                    → trigger heartbeat
GET    /v1/heartbeat/config             → HEARTBEAT.md
PUT    /v1/heartbeat/config             → update HEARTBEAT.md
```

#### Audit
```
GET    /v1/audit?limit=50&level=yellow → recent audit events
GET    /v1/audit/summary?period=week    → audit statistics
```

### 5.3 Authentication

The gateway uses a simple bearer token scheme:

1. On first install, daemon generates a random 32-byte token: `openssl rand -hex 32`
2. Token is stored in `~/.aegis/config.yaml` as `gateway.token`
3. Clients store the token in their own secure storage (Keychain on macOS/iOS, EncryptedSharedPreferences on Android)
4. All HTTP requests include `Authorization: Bearer <token>`
5. The gateway validates the token against the daemon's copy (read via UDS)

For messaging platforms (Telegram, Feishu), each platform uses its own webhook verification mechanism. Platform-specific secrets are configured separately and never exposed to clients.

### 5.4 Platform Adapters

Platform adapters are independent asyncio tasks that live inside the gateway process:

```
gateway/
├── adapters/
│   ├── telegram.py
│   ├── feishu.py
│   ├── discord.py
│   └── base.py          # Abstract adapter interface
└── main.py
```

Each adapter implements:
```python
class PlatformAdapter(ABC):
    @abstractmethod
    async def start(self) -> None:
        """Start listening for inbound messages."""

    @abstractmethod
    async def stop(self) -> None:
        """Stop the adapter gracefully."""

    @abstractmethod
    async def send(self, channel_id: str, message: AegisMessage) -> None:
        """Send a message to the platform."""

    @abstractmethod
    def get_webhook_route(self) -> str:
        """Return the webhook path for platform configuration."""
```

---

## 6. Workspace System

The workspace is the agent's "mind on disk." It is a directory of markdown files that mirror the SQLite database in a human-readable format.

```
~/.aegis/workspace/
├── IDENTITY.md            # Agent's name, emoji, personality traits
├── SOUL.md               # Core values, behavioral boundaries
├── USER.md               # User's name, preferences, timezone
├── AGENTS.md             # Safety policy (red/yellow/green tiers)
├── HEARTBEAT.md          # Heartbeat configuration
├── MEMORY.md             # Long-term memory (merged from SQLite)
├── GOALS.md              # Goal Mode projects and criteria tracking
├── SKILLS.md             # Installed skills manifest (auto-generated)
│
├── memory/               # Daily memory logs (append-only)
│   ├── 2026-05-02.md
│   └── 2026-05-01.md
│
├── goals/                # Goal Mode working directories (per goal)
│   └── G-001/            # One directory per goal
│       ├── GOAL.md       # This goal's definition
│       ├── specs_v0001.md
│       ├── code_v0001/
│       ├── tests_v0001/
│       └── VERIFICATION.md
│
└── projects/            # Per-project context
    └── project-name/
        ├── README.md
        └── CONTEXT.md
```

### File Formats

**MEMORY.md** — Structured long-term memory:
```markdown
# Aegis Memory

## User Profile
- Name: 邢易成
- Timezone: Asia/Shanghai
- Preferred language: Chinese (primary), English
- Response style: Direct, no filler

## Active Projects

### polymarket-arb-system
- **Started:** 2026-03-18
- **Status:** Algorithm implemented, needs API key
- **Key files:** optimizer.py, orderbook.py, risk.py
- **Next:** Connect real Polymarket WebSocket

### ecommerce-design-agent
- **Started:** 2026-04-03
- **Status:** Backend complete, frontend in progress
- **Key files:** backend/main.py, frontend/src/

## Technical Preferences
- Python 3.11+, async-first
- React 19 + TypeScript + Tailwind CSS
- Prefer file-based config over env vars where possible

## Learned Patterns
- MiniMax M2.7-highspeed handles long context well
- When in doubt, read the file first
- Safety first: yellow commands always log
```

**Daily Log** (`memory/YYYY-MM-DD.md`):
```markdown
# 2026-05-02

## Session: 09:15-12:00
- Helped user research Kelly criterion for Polymarket
- Discussed Bregman projection + Frank-Wolfe convergence
- Generated optimizer.py draft

## Decisions
- [10:30] Use integer programming over brute force
- [11:15] Kelly coefficient k=0.25 (conservative)

## Yellow Events
- [10:05] sudo pip install numpy scipy  # Dependency

## Discoveries
- Polymarket WS: wss://ws.polymarket.com
- MiniMax M2.7 context: 200k tokens
```

### 6.1 File Sync Protocol

The daemon maintains a background task that syncs SQLite writes to workspace files:

```
Write to SQLite
    ↓
Queue file sync event
    ↓
Background task (debounced 500ms)
    ↓
Write to corresponding .md file
    ↓
On cold start: if .md exists but SQLite empty, import to SQLite
```

This ensures:
1. The daemon is always fast (SQLite)
2. The user can always read/edit (markdown)
3. On restart, everything is consistent

---

## 7. Client Architecture

### 7.1 Shared React Application

One React codebase compiled to three targets:

| Target | Framework | Build Output |
|--------|-----------|-------------|
| Web | Vite | Static files served by gateway or any static host |
| Desktop | Tauri | Native macOS .dmg / Windows .exe |
| Mobile | Capacitor | iOS .ipa via Xcode / Android .apk via Studio |

**Tech Stack:**
```
React 19 + TypeScript
Vite 6 (build tool)
Tailwind CSS 4 + shadcn/ui (components)
Zustand (state management)
React Router v7 (routing)
React Hook Form + Zod (forms)
Native EventSource (SSE)
Workbox (PWA service worker)
```

### 7.2 Client Features

#### Chat (Primary View)
- Full conversation history with infinite scroll
- Streaming text (SSE)
- Tool call display (inline, collapsible)
- Thinking block (collapsible reasoning)
- File/image attachments
- Code syntax highlighting
- Copy message, regenerate, edit-and-resubmit

#### Workspace Browser
- Hierarchical file tree
- Markdown renderer with GitHub-flavored markdown
- Edit mode for plain-text files
- Diff view for changes
- Create / delete / rename files

#### Memory Panel
- Search across all memory
- Timeline view of daily logs
- Manual memory entry
- Memory refinement trigger

#### Skills Browser
- Grid of installed skills with descriptions
- Search skill registry
- Skill detail view (SKILL.md rendered)
- One-click install / uninstall

#### Safety Audit
- Chronological list of yellow/red events
- Filter by level, date, session
- Weekly summary statistics
- Green-list / block-list management

#### Heartbeat Monitor
- Current state display
- Recent notifications
- Check configuration editor
- Manual trigger

#### Settings
- Model / provider configuration
- API keys management
- User profile editor (updates USER.md)
- Agent identity editor (updates IDENTITY.md)
- Safety rules editor (updates AGENTS.md)
- Theme (light / dark / system)

### 7.3 Desktop Client (Tauri)

**Why Tauri:**
- ~5MB binary vs Electron's ~50MB
- Native macOS window with system chrome
- No Node.js in production binary
- Rust backend can invoke Python daemon directly via UDS

**Desktop-Specific Features:**
- Menu bar tray icon (show/hide, quick actions)
- Global keyboard shortcuts
- Native notifications
- System clipboard integration
- Auto-start on login (optional)
- Background daemon management

### 7.4 Mobile Client (Capacitor)

**Why Capacitor:**
- Same React codebase as web/desktop
- Native iOS/Android from one build
- Push notifications via native plugins
- Biometric authentication
- Offline-first with service worker

**Mobile-Specific Features:**
- Voice input (Web Speech API)
- TTS playback (Edge TTS / ElevenLabs)
- Push notifications (urgent heartbeat events)
- Face ID / Touch ID unlock
- Offline message queue (send when reconnected)

---

## 8. Database Schema

Full SQLite schema in Section 4.2. Here are the key relationships:

```
sessions (1) ──────< messages (many)
sessions (1) ──────< audit_log (many)

memory (standalone, keyed by key)

skills (1) ──────< skill_files (many)

sessions (1) ──────< memory_events (many)
```

### 8.1 Indexes
```sql
CREATE INDEX idx_messages_session ON messages(session_id);
CREATE INDEX idx_messages_created ON messages(created_at);
CREATE INDEX idx_audit_timestamp ON audit_log(timestamp);
CREATE INDEX idx_audit_level ON audit_log(level);
CREATE INDEX idx_memory_updated ON memory(updated_at);
CREATE INDEX idx_sessions_updated ON sessions(updated_at);
```

---

## 9. Security

### 9.1 Threat Model

| Threat | Mitigation |
|--------|-----------|
| Token theft | Token never leaves device; HTTPS only via Tailscale |
| Malicious skill | Skills are reviewable before install; sandboxed execution |
| Prompt injection | User messages are validated before injection into prompts |
| Data exfiltration | No external data egress without user action; audit log tracks all reads |
| Unauthorized access | Bearer token + per-platform verification |
| Memory corruption | SQLite with WAL mode; daily file backup |

### 9.2 Skill Sandboxing

Skills execute in isolated subprocesses with resource limits:
- Timeout: 60 seconds per skill step
- Memory: 512MB limit
- Network: blocked by default; explicitly allow domains in SKILL.md
- File system: read-only except skill's own directory

### 9.3 Privacy

- All data stored locally on the user's macmini
- No telemetry, no analytics, no phone-home
- Tailscale VPN for remote access (end-to-end encrypted)
- User data never leaves the device unless explicitly requested (e.g., "email this to someone")

---

## 10. Project Structure

```
aegis/
├── SPEC.md                          # This document
├── README.md                        # Quick start guide
│
├── daemon/                          # Agent daemon (Python)
│   ├── pyproject.toml
│   ├── src/
│   │   └── aegis/
│   │       ├── __init__.py
│   │       ├── daemon.py            # Main entry point
│   │       ├── runtime/             # Conversation loop
│   │       │   ├── __init__.py
│   │       │   ├── agent.py         # AIAgent class
│   │       │   ├── context.py       # Context builder
│   │       │   └── tools.py         # Tool registry
│   │       ├── memory/              # Memory engine
│   │       │   ├── __init__.py
│   │       │   ├── db.py            # SQLite operations
│   │       │   ├── files.py         # File sync
│   │       │   └── search.py        # Full-text search
│   │       ├── skills/              # Skill system
│   │       │   ├── __init__.py
│   │       │   ├── loader.py       # SKILL.md parser
│   │       │   ├── executor.py     # Skill runner
│   │       │   └── auto_save.py    # Conversation → skill
│   │       ├── safety/             # Safety policy
│   │       │   ├── __init__.py
│   │       │   ├── policy.py       # Red/yellow/green engine
│   │       │   └── audit.py        # Audit logger
│   │       ├── heartbeat/           # Heartbeat system
│   │       │   ├── __init__.py
│   │       │   ├── scheduler.py    # Interval scheduler
│   │       │   └── checks/         # Per-check implementations
│   │       │       ├── email.py
│   │       │       ├── calendar.py
│   │       │       └── weather.py
│   │       ├── rpc/                # JSON-RPC over UDS
│   │       │   ├── __init__.py
│   │       │   ├── server.py       # RPC server
│   │       │   └── protocol.py     # JSON-RPC types
│   │       └── workspace/          # Workspace management
│   │           ├── __init__.py
│   │           ├── files.py        # File operations
│   │           └── bootstrap.py    # First-run setup
│   └── tests/
│
├── gateway/                          # API gateway (Python)
│   ├── pyproject.toml
│   ├── src/
│   │   └── aegis_gateway/
│   │       ├── __init__.py
│   │       ├── main.py             # FastAPI app
│   │       ├── routes/             # API routes
│   │       │   ├── __init__.py
│   │       │   ├── chat.py
│   │       │   ├── workspace.py
│   │       │   ├── memory.py
│   │       │   ├── skills.py
│   │       │   ├── sessions.py
│   │       │   ├── heartbeat.py
│   │       │   ├── audit.py
│   │       │   └── platforms.py
│   │       ├── middleware/          # Auth, rate limit
│   │       │   ├── __init__.py
│   │       │   ├── auth.py
│   │       │   └── rate_limit.py
│   │       ├── sse.py              # SSE streaming
│   │       ├── rpc_client.py       # Client to daemon
│   │       └── adapters/           # Platform adapters
│   │           ├── __init__.py
│   │           ├── base.py
│   │           ├── telegram.py
│   │           ├── feishu.py
│   │           └── discord.py
│   └── tests/
│
├── web/                             # React web client
│   ├── package.json
│   ├── vite.config.ts
│   ├── tailwind.config.ts
│   ├── src/
│   │   ├── main.tsx
│   │   ├── App.tsx
│   │   ├── api/                   # API client
│   │   │   ├── client.ts
│   │   │   ├── endpoints/
│   │   │   └── sse.ts
│   │   ├── components/
│   │   │   ├── ui/               # shadcn/ui base
│   │   │   ├── chat/
│   │   │   ├── workspace/
│   │   │   ├── memory/
│   │   │   ├── skills/
│   │   │   ├── safety/
│   │   │   ├── heartbeat/
│   │   │   ├── layout/
│   │   │   └── settings/
│   │   ├── pages/
│   │   ├── stores/
│   │   ├── hooks/
│   │   └── types/
│   └── public/
│
├── desktop/                         # Tauri desktop app
│   ├── src-tauri/
│   │   ├── Cargo.toml
│   │   ├── tauri.conf.json
│   │   └── icons/
│   ├── src/                       # Rust backend
│   └── package.json
│
├── mobile/                          # Capacitor mobile app
│   ├── src-app/
│   ├── ios/
│   ├── android/
│   └── capacitor.config.ts
│
├── scripts/
│   ├── install.sh                 # One-line installer
│   ├── uninstall.sh
│   └── migrate-from-hermes.sh
│
└── docs/
    ├── QUICKSTART.md
    ├── SKILL_FORMAT.md
    ├── WORKSPACE.md
    ├── SAFETY.md
    └── API.md
```

---

## 11. Implementation Roadmap

### Phase 1: Core (Weeks 1-3)

**Daemon — minimum viable agent:**
- [ ] Project scaffolding (monorepo with daemon/ + gateway/ + web/)
- [ ] SQLite database setup with full schema
- [ ] JSON-RPC server over Unix domain socket
- [ ] Basic conversation loop (OpenAI-compatible message format)
- [ ] Tool registry (file read/write, shell command, web search)
- [ ] Safety policy engine (red/yellow/green)
- [ ] Audit logging
- [ ] Workspace file sync (SQLite ↔ markdown)
- [ ] First-run bootstrap (IDENTITY.md, SOUL.md, USER.md creation)
- [ ] CLI client (`aegis chat`)

**Gateway — minimum viable API:**
- [ ] FastAPI setup with auth middleware
- [ ] POST /v1/chat → daemon RPC
- [ ] SSE stream for chat responses
- [ ] GET /v1/workspace/* (file operations)
- [ ] GET /v1/memory, /v1/memory/search
- [ ] GET /v1/sessions
- [ ] Health check endpoint

**First integration:**
- [ ] CLI talks to gateway via HTTP
- [ ] Basic HTML test page at / (for quick sanity check)

### Phase 2: Client (Weeks 4-5)

**Web client:**
- [ ] React + Vite + TypeScript + Tailwind setup
- [ ] Chat page with SSE streaming
- [ ] Workspace file browser
- [ ] Memory search page
- [ ] Session list + resume
- [ ] Login (enter token)
- [ ] Deploy as PWA

**Desktop (Tauri):**
- [ ] Tauri project setup
- [ ] Connect to local gateway
- [ ] Menu bar tray
- [ ] Global shortcuts
- [ ] macOS .dmg build

### Phase 3: Intelligence (Weeks 6-7)

- [ ] Skill system (load, save, invoke)
- [ ] Heartbeat system (email, calendar, weather checks)
- [ ] Context compression (safeguard mode)
- [ ] Memory refinement (daily → weekly → MEMORY.md)
- [ ] BOOTSTRAP.md guided setup flow
- [ ] Skill auto-save after complex tasks
- [ ] Goal Mode core loop (Master + Subagent + Criteria evaluator)

### Phase 4: Goal Mode (Weeks 8-9)

- [ ] Subagent spawn/restart mechanism
- [ ] Automatic criteria verification (test runner, diff)
- [ ] Artifact versioning (specs_vXXXX + code_vXXXX + tests_vXXXX)
- [ ] GOALS.md workspace integration
- [ ] Token budget tracking + warnings
- [ ] Crash recovery for active goals
- [ ] Multi-agent delegation (sub-subagents)

### Phase 5: Platform (Weeks 10-11)

- [ ] Telegram adapter
- [ ] Feishu adapter
- [ ] Discord adapter
- [ ] Multi-agent routing (channel-based bindings)
- [ ] OAuth providers (MiniMax Portal, OpenAI Codex)

### Phase 6: Mobile (Weeks 12-13)

- [ ] Capacitor setup
- [ ] Mobile navigation (tab bar)
- [ ] Chat screen with voice input
- [ ] Push notifications
- [ ] Biometric auth
- [ ] Offline mode
- [ ] iOS TestFlight + Android APK builds

### Phase 7: Polish (Weeks 14-15)

- [ ] Command palette (Cmd+K)
- [ ] Tailscale remote access guide
- [ ] Skill registry + publish flow
- [ ] Memory timeline visualization
- [ ] Audit log dashboard with charts
- [ ] Comprehensive error messages
- [ ] Documentation

---

## 12. Technology Choices

| Component | Choice | Rationale |
|-----------|--------|-----------|
| **Daemon language** | Python 3.11 | Async ecosystem, LLMs are Python-native, user can read/extend |
| **Daemon framework** | asyncio + json-rpc | No heavy framework; direct control |
| **Gateway language** | Python 3.11 | Shared with daemon |
| **Gateway framework** | FastAPI + uvicorn | Best async HTTP + SSE support |
| **Database** | SQLite (WAL mode) | Zero-config, reliable, portable |
| **Client framework** | React 19 + TypeScript | Largest ecosystem, shared across all surfaces |
| **Client build** | Vite 6 | Fast HMR, great DX |
| **Desktop** | Tauri 2 (Rust) | Small binary, native macOS, no Node.js |
| **Mobile** | Capacitor 7 | Same React codebase as web/desktop |
| **Styling** | Tailwind CSS 4 + shadcn/ui | Fast development, consistent design |
| **State** | Zustand | Minimal boilerplate, TypeScript-native |
| **Real-time** | SSE (Server-Sent Events) | Simple, reliable, works through proxies |
| **Auth** | Bearer token (32-byte random) | Simple, no PKI needed |
| **Remote access** | Tailscale Funnel | Zero-config, end-to-end encrypted |
| **Testing** | pytest (daemon/gateway), Vitest (web) | Industry standard per layer |

---

## 13. Comparison with Precursors

| Aspect | Hermes | OpenClaw | Goal-Driven | **Aegis (this spec)** |
|--------|--------|----------|------------|----------------------|
| **Architecture** | Monolithic Python | Node.js binary | Prompt template | **Daemon + Gateway + Clients** |
| **Gateway** | Hermes gateway (Python, monolith) | Built-in | N/A | **Separate FastAPI service** |
| **Memory** | SQLite (sessions) + YAML | Markdown files | N/A | **SQLite + markdown sync** |
| **Identity** | None | IDENTITY.md + SOUL.md | N/A | **IDENTITY.md + SOUL.md + DB** |
| **Safety** | Approve/deny | Red/yellow/green | N/A | **Red/yellow/green + audit DB** |
| **Skills** | SKILL.md (excellent) | N/A | N/A | **SKILL.md + auto-save** |
| **Client** | CLI + web (basic) | Native macOS | N/A | **Web + Tauri + Capacitor** |
| **Multi-agent** | Profiles (process-level) | Workspace binding | 1 Master + 1 Sub | **Channel-based routing + Goal Mode** |
| **Heartbeat** | None | HEARTBEAT.md | N/A | **HEARTBEAT.md + asyncio scheduler** |
| **Workspace** | Sessions only | Full workspace | N/A | **SQLite + markdown mirror** |
| **Context compression** | Safeguard mode | Unknown | N/A | **Safeguard mode (from Hermes)** |
| **Long-running autonomy** | None | None | Master/Sub loop | **Goal Mode (Master + Sub + Criteria)** |
| **Spec versioning** | None | None | specs_vXXXX.md | **specs_vXXXX.md + code_vXXXX + tests_vXXXX** |
| **Config** | YAML | JSON | Prompt | **YAML + .env** |
| **Database** | SQLite (sessions) | None | N/A | **Full SQLite (memory, skills, audit, goals)** |
| **Transport** | In-process | In-process | N/A | **UDS (daemon↔gateway) + HTTP (client↔gateway)** |
| **Startup** | `hermes chat` | Guided | Prompt copy-paste | **`aegis init` → 5 questions → ready** |

---

*Last updated: 2026-05-02 | v0.1*
