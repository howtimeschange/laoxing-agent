# Gateway Web Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the FastAPI gateway speak reliably to the daemon over Unix Domain Socket JSON-RPC and expose routes that match the React client.

**Architecture:** The daemon remains the source of truth for sessions, chat, memory, skills, audit, heartbeat, and goals. The gateway owns transport concerns: JSON-RPC request framing, route prefixes, SSE formatting, and HTTP error mapping. The web client consumes only `/api/...` gateway endpoints.

**Tech Stack:** Python 3.11 asyncio, FastAPI, Unix Domain Sockets, JSON-RPC 2.0, React/Vite/TypeScript.

---

### Task 1: RPC Client Contract

**Files:**
- Create: `gateway/tests/test_rpc_client.py`
- Modify: `gateway/src/aegis_gateway/rpc_client.py`

- [x] **Step 1: Write failing tests** for request IDs, JSON-RPC errors, reconnect after closed sockets, and concurrent calls.
- [x] **Step 2: Run tests to verify failure** with `PYTHONPATH=gateway/src .venv/bin/python -m unittest gateway.tests.test_rpc_client -v`.
- [x] **Step 3: Implement client fixes** with unique request IDs, a request lock for the single stream connection, connection reset on broken sockets, and explicit response validation.
- [x] **Step 4: Run tests to verify pass** with the same unittest command.

### Task 2: Gateway Routes

**Files:**
- Create: `gateway/tests/test_gateway_routes.py`
- Modify: `gateway/src/aegis_gateway/main.py`
- Modify: `gateway/src/aegis_gateway/routes/session.py`
- Modify: `gateway/src/aegis_gateway/routes/goals.py`
- Modify: `gateway/src/aegis_gateway/routes/api.py`

- [x] **Step 1: Write failing route tests** for `/api/health`, `/api/sessions/`, `/api/sessions/{id}/messages`, `/api/goals/`, `/api/skills/`, and `/api/capabilities`.
- [x] **Step 2: Run tests to verify failure** with `PYTHONPATH=gateway/src .venv/bin/python -m unittest gateway.tests.test_gateway_routes -v`.
- [x] **Step 3: Fix router mounting and payload normalization** so the route paths match the web client and SSE emits usable chunk/done events.
- [x] **Step 4: Run tests to verify pass** with the same unittest command.

### Task 3: Daemon Session Compatibility

**Files:**
- Create: `daemon/tests/test_daemon_contracts.py`
- Modify: `daemon/src/aegis/memory/db.py`
- Modify: `daemon/src/aegis/rpc/server.py`

- [x] **Step 1: Write failing tests** for `Database.create_session(title=...)`, `session_create`, `session_list`, and `session_get` response shapes.
- [x] **Step 2: Run tests to verify failure** with `PYTHONPATH=daemon/src .venv/bin/python -m unittest daemon.tests.test_daemon_contracts -v`.
- [x] **Step 3: Store titles in session metadata and return both `id` and `session_id` for client compatibility.**
- [x] **Step 4: Run tests to verify pass** with the same unittest command.

### Task 4: Web API Alignment

**Files:**
- Modify: `web/src/api/client.ts`
- Modify: `web/src/types/index.ts`
- Modify: `web/src/hooks/useChat.ts`
- Modify: `web/src/hooks/useGoals.ts`
- Modify: `web/src/components/Sidebar.tsx`
- Modify: `web/src/components/GoalPanel.tsx`
- Modify: `web/src/components/HealthStatus.tsx`

- [x] **Step 1: Build to expose TypeScript contract errors** with `cd web && npm run build`.
- [x] **Step 2: Normalize frontend types to gateway responses** including `id`/`session_id`, `criteria: string[]`, `event_type`, `created_at`, and health `daemon`.
- [x] **Step 3: Make SSE parser handle standard multi-line event blocks and daemon final responses.**
- [x] **Step 4: Run `cd web && npm run build` again and fix remaining compile errors.**

### Task 5: End-to-End Verification

**Files:**
- No additional files expected.

- [x] **Step 1: Run backend unit tests** for gateway and daemon contracts.
- [x] **Step 2: Run import smoke checks** for daemon and gateway.
- [ ] **Step 3: Start daemon and gateway locally if feasible, then hit health/session/chat endpoints.**
- [x] **Step 4: Report verification results and any remaining operational caveats.**
