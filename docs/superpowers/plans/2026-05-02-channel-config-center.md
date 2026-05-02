# Channel Config Center Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the second-stage channel configuration center: list/update/test channels, keep a channel directory, and support pairing requests/approval.

**Architecture:** Daemon owns persisted channel config, directory cache, and pairing state under the Aegis config directory. Gateway forwards REST calls to daemon RPC. Web Settings adds a channel panel beside the model panel, so operators can configure adapters and approve pairing codes before real platform adapters are wired in.

**Tech Stack:** Python 3.11 dataclasses/JSON/YAML, daemon JSON-RPC over UDS, FastAPI, React/Vite/TypeScript.

---

### Task 1: Daemon Channel Registry, Directory, and Pairing

**Files:**
- Modify: `daemon/src/aegis/config.py`
- Create: `daemon/src/aegis/channel_registry.py`
- Create: `daemon/src/aegis/channel_directory.py`
- Create: `daemon/src/aegis/pairing.py`
- Modify: `daemon/src/aegis/rpc/server.py`
- Test: `daemon/tests/test_daemon_contracts.py`

- [x] **Step 1: Write failing daemon tests** for `ChannelConfig` round-trip, `channels_list`, `channel_update`, `channel_test`, `pairing_create`, `pairing_approve`, and `pairing_list`.
- [x] **Step 2: Implement channel dataclasses and static platform registry.**
- [x] **Step 3: Implement atomic JSON channel directory and pairing store.**
- [x] **Step 4: Implement daemon RPC methods and config persistence.**
- [x] **Step 5: Run daemon tests until green.**

### Task 2: Gateway Channel API

**Files:**
- Modify: `gateway/src/aegis_gateway/rpc_client.py`
- Modify: `gateway/src/aegis_gateway/models.py`
- Modify: `gateway/src/aegis_gateway/routes/api.py`
- Test: `gateway/tests/test_gateway_routes.py`

- [x] **Step 1: Write failing gateway route tests** for `GET /api/channels`, `PATCH /api/channels/{id}`, `POST /api/channels/{id}/test`, `POST /api/channels/{id}/pairing`, `POST /api/pairing/approve`, and `GET /api/pairing`.
- [x] **Step 2: Add RPC client convenience methods.**
- [x] **Step 3: Add route handlers that forward payloads to daemon RPC.**
- [x] **Step 4: Run gateway tests until green.**

### Task 3: Web Channel Settings

**Files:**
- Modify: `web/src/api/client.ts`
- Modify: `web/src/components/SettingsPage.tsx`

- [x] **Step 1: Add typed channel API client functions.**
- [x] **Step 2: Add a channel settings panel with platform list, enabled/home/env/policy controls, test button, pairing request button, pending list, and approve action.**
- [x] **Step 3: Run `cd web && npm run build` until green.**

### Task 4: Verification

**Files:**
- No additional files expected.

- [x] **Step 1: Run daemon and gateway unittest commands.**
- [x] **Step 2: Run web build.**
- [x] **Step 3: Smoke test channel REST endpoints against a temporary daemon UDS.**
