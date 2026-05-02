# Model Config Center Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a first usable model configuration center so Aegis can view, edit, test, and use model provider settings instead of hiding 401 failures behind static defaults.

**Architecture:** Daemon owns persisted config and model probing. Gateway forwards REST calls to daemon RPC. Web Settings becomes the operator surface for model/provider/base URL/API key env/test/save.

**Tech Stack:** Python 3.11 dataclasses/asyncio/aiohttp/YAML, FastAPI JSON-RPC gateway, React/Vite/TypeScript.

---

### Task 1: Daemon Model Config

**Files:**
- Modify: `daemon/src/aegis/config.py`
- Create: `daemon/src/aegis/model_registry.py`
- Modify: `daemon/src/aegis/rpc/server.py`
- Test: `daemon/tests/test_daemon_contracts.py`

- [x] **Step 1: Write failing daemon tests** for config round-trip, redacted `config_get`, `model_update`, `models_list`, and `model_test`.
- [x] **Step 2: Implement config dataclasses and curated provider/model registry.**
- [x] **Step 3: Implement daemon RPC methods and persist updated model config.**
- [x] **Step 4: Run daemon tests until green.**

### Task 2: Gateway API

**Files:**
- Modify: `gateway/src/aegis_gateway/rpc_client.py`
- Modify: `gateway/src/aegis_gateway/models.py`
- Modify: `gateway/src/aegis_gateway/routes/api.py`
- Test: `gateway/tests/test_gateway_routes.py`

- [x] **Step 1: Write failing gateway route tests** for `GET /api/config`, `PATCH /api/model`, and `POST /api/model/test`.
- [x] **Step 2: Add RPC client convenience methods and route handlers.**
- [x] **Step 3: Run gateway route tests until green.**

### Task 3: Web Settings

**Files:**
- Modify: `web/src/api/client.ts`
- Create: `web/src/components/SettingsPage.tsx`
- Modify: `web/src/App.tsx`

- [x] **Step 1: Add typed config/model client functions.**
- [x] **Step 2: Replace placeholder settings with model configuration form.**
- [x] **Step 3: Run `cd web && npm run build` until green.**

### Task 4: Verification

**Files:**
- No additional files expected.

- [x] **Step 1: Run daemon and gateway unittest commands.**
- [x] **Step 2: Run web build.**
- [x] **Step 3: Smoke test config endpoints with daemon/gateway if feasible.**
