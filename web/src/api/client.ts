/**
 * Aegis API Client - typed wrapper around gateway REST/SSE endpoints.
 */

const BASE = '/api';

function headers() {
  return {
    'Content-Type': 'application/json',
  };
}

async function request(input: RequestInfo | URL, init: RequestInit = {}, timeoutMs = 4_000): Promise<Response> {
  if (init.signal) {
    return fetch(input, init);
  }

  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(input, { ...init, signal: controller.signal });
  } finally {
    window.clearTimeout(timeout);
  }
}

async function readJson<T>(res: Response, message: string): Promise<T> {
  if (!res.ok) throw new Error(`${message}: ${res.status}`);
  return res.json() as Promise<T>;
}

// ============================================================================
// Config / Models API
// ============================================================================

export type ApiMode = 'chat_completions' | 'anthropic_messages' | 'codex_responses';

export interface ProviderInfo {
  id: string;
  name: string;
  base_url: string;
  api_key_env: string;
  api_mode: ApiMode | string;
  auth_type: string;
  context_length?: number | null;
}

export interface ModelConfig {
  default: string;
  model: string;
  provider: string;
  base_url: string;
  api_key_env: string;
  api_key_set: boolean;
  api_mode: ApiMode | string;
  max_tokens: number;
  temperature: number;
  timeout: number;
  context_length?: number | null;
  reasoning?: string | null;
  fallback_chain?: Array<{
    provider?: string;
    model?: string;
    base_url?: string;
    api_mode?: string;
  }>;
}

export interface ModelInfo {
  id: string;
  name: string;
  provider?: string | null;
}

export interface ConfigResponse {
  model: ModelConfig;
  providers: Record<string, ProviderInfo>;
  channels?: Record<string, ChannelConfig>;
  channel_registry?: Record<string, ChannelRegistryInfo>;
}

export interface ModelsResponse {
  current?: ModelConfig | null;
  providers: Record<string, ProviderInfo>;
  models: ModelInfo[];
  aliases?: Record<string, { provider: string; model: string }>;
}

export interface ModelUpdatePayload {
  default?: string;
  model?: string;
  provider?: string;
  base_url?: string;
  api_key?: string;
  api_key_env?: string;
  api_mode?: string;
  max_tokens?: number;
  temperature?: number;
  timeout?: number;
  context_length?: number;
  reasoning?: string;
  fallback_chain?: Array<Record<string, unknown>>;
}

export interface ModelUpdateResponse {
  ok: boolean;
  model: ModelConfig;
}

export interface ModelTestResult {
  ok: boolean;
  status: string;
  latency_ms?: number;
  model: string;
  provider: string;
  base_url: string;
  error?: string;
}

export async function getConfig(): Promise<ConfigResponse> {
  const res = await request(`${BASE}/config`, {
    headers: headers(),
  });
  return readJson<ConfigResponse>(res, 'Failed to load config');
}

export async function listModels(): Promise<ModelsResponse> {
  const res = await request(`${BASE}/models`, {
    headers: headers(),
  });
  return readJson<ModelsResponse>(res, 'Failed to list models');
}

export async function updateModel(params: ModelUpdatePayload): Promise<ModelUpdateResponse> {
  const res = await request(`${BASE}/model`, {
    method: 'PATCH',
    headers: headers(),
    body: JSON.stringify(params),
  });
  return readJson<ModelUpdateResponse>(res, 'Failed to update model');
}

export async function testModel(params?: ModelUpdatePayload): Promise<ModelTestResult> {
  const res = await request(`${BASE}/model/test`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(params || {}),
  }, 30_000);
  return readJson<ModelTestResult>(res, 'Failed to test model');
}

export async function listModelAliases(): Promise<{ aliases: Record<string, { provider: string; model: string }> }> {
  const res = await request(`${BASE}/model/aliases`, {
    headers: headers(),
  });
  return readJson(res, 'Failed to list model aliases');
}

export async function switchModel(params: { model: string; provider?: string }): Promise<ModelUpdateResponse> {
  const res = await request(`${BASE}/model/switch`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(params),
  });
  return readJson<ModelUpdateResponse>(res, 'Failed to switch model');
}

// ============================================================================
// Tools / Terminal / Commands API
// ============================================================================

export interface ToolInfo {
  name: string;
  description?: string | null;
  parameters?: Record<string, unknown>;
  risk_level?: string | null;
}

export interface ToolsetInfo {
  id: string;
  tools: string[];
  available: boolean;
  requirements: string[];
}

export interface ToolsResponse {
  tools: ToolInfo[];
  toolsets: Record<string, ToolsetInfo>;
}

export interface TerminalBackendInfo {
  id: string;
  name: string;
  available: boolean;
  status: string;
  description: string;
}

export interface TerminalBackendsResponse {
  backends: Record<string, TerminalBackendInfo>;
  default_workdir: string;
}

export interface TerminalRunResult {
  ok: boolean;
  backend: string;
  status: string;
  command?: string;
  workdir?: string;
  stdout: string;
  stderr: string;
  returncode: number;
}

export interface SlashCommandInfo {
  name: string;
  summary: string;
  usage: string;
  target: string;
  aliases: string[];
}

export async function listTools(): Promise<ToolsResponse> {
  const res = await request(`${BASE}/tools`, {
    headers: headers(),
  });
  return readJson<ToolsResponse>(res, 'Failed to list tools');
}

export async function callTool(toolName: string, argumentsPayload: Record<string, unknown>) {
  const res = await request(`${BASE}/tools/${encodeURIComponent(toolName)}/call`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({ arguments: argumentsPayload }),
  }, 120_000);
  return readJson<Record<string, unknown>>(res, 'Failed to call tool');
}

export async function listTerminalBackends(): Promise<TerminalBackendsResponse> {
  const res = await request(`${BASE}/terminal/backends`, {
    headers: headers(),
  });
  return readJson<TerminalBackendsResponse>(res, 'Failed to list terminal backends');
}

export async function runTerminal(params: {
  command: string;
  backend?: string;
  workdir?: string;
  timeout?: number;
}): Promise<TerminalRunResult> {
  const res = await request(`${BASE}/terminal/run`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(params),
  }, 120_000);
  return readJson<TerminalRunResult>(res, 'Failed to run terminal command');
}

export async function listCommands(): Promise<{ commands: SlashCommandInfo[] }> {
  const res = await request(`${BASE}/commands`, {
    headers: headers(),
  });
  return readJson(res, 'Failed to list commands');
}

// ============================================================================
// Channels API
// ============================================================================

export interface DirectoryEntry {
  id: string;
  name: string;
  type?: string;
  metadata?: Record<string, unknown>;
  updated_at?: number;
}

export interface ChannelRegistryInfo {
  id: string;
  name: string;
  token_env: string;
  home_env: string;
  supports_pairing: boolean;
  supports_directory: boolean;
  adapter: string;
  policies: string[];
}

export interface ChannelConfig {
  id: string;
  name: string;
  enabled: boolean;
  configured: boolean;
  token_env: string;
  home_env?: string;
  home_channel: string;
  pairing_enabled: boolean;
  policy: string;
  settings: Record<string, unknown>;
  directory: DirectoryEntry[];
  supports_pairing: boolean;
  supports_directory: boolean;
  adapter: string;
  policies: string[];
}

export interface PairingPending {
  platform: string;
  code: string;
  user_id: string;
  user_name?: string;
  created_at?: number;
}

export interface PairingApproved {
  platform: string;
  user_id: string;
  user_name?: string;
  approved_at?: number;
}

export interface ChannelsResponse {
  channels: ChannelConfig[];
  registry: Record<string, ChannelRegistryInfo>;
  directory: {
    updated_at: number | null;
    platforms: Record<string, DirectoryEntry[]>;
  };
  pairing: {
    pending: PairingPending[];
    approved: PairingApproved[];
  };
}

export interface ChannelUpdatePayload {
  enabled?: boolean;
  token_env?: string;
  home_channel?: string;
  home_channel_name?: string;
  home_channel_type?: string;
  pairing_enabled?: boolean;
  policy?: string;
  settings?: Record<string, unknown>;
}

export interface ChannelTestResult {
  ok: boolean;
  status: string;
  channel: string;
  adapter?: string;
  token_env?: string;
  home_channel?: string;
}

export async function listChannels(): Promise<ChannelsResponse> {
  const res = await request(`${BASE}/channels`, {
    headers: headers(),
  });
  return readJson<ChannelsResponse>(res, 'Failed to list channels');
}

export async function updateChannel(channelId: string, params: ChannelUpdatePayload) {
  const res = await request(`${BASE}/channels/${encodeURIComponent(channelId)}`, {
    method: 'PATCH',
    headers: headers(),
    body: JSON.stringify(params),
  });
  return readJson<{ ok: boolean; channel: ChannelConfig }>(res, 'Failed to update channel');
}

export async function testChannel(channelId: string): Promise<ChannelTestResult> {
  const res = await request(`${BASE}/channels/${encodeURIComponent(channelId)}/test`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({}),
  });
  return readJson<ChannelTestResult>(res, 'Failed to test channel');
}

export async function createPairing(channelId: string, params: { user_id: string; user_name?: string }) {
  const res = await request(`${BASE}/channels/${encodeURIComponent(channelId)}/pairing`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(params),
  });
  return readJson<PairingPending>(res, 'Failed to create pairing code');
}

export async function approvePairing(params: { platform: string; code: string }) {
  const res = await request(`${BASE}/pairing/approve`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(params),
  });
  return readJson<{ ok: boolean; approved: PairingApproved }>(res, 'Failed to approve pairing code');
}

export async function listPairing(platform?: string) {
  const query = platform ? `?platform=${encodeURIComponent(platform)}` : '';
  const res = await request(`${BASE}/pairing${query}`, {
    headers: headers(),
  });
  return readJson<{ pending: PairingPending[]; approved: PairingApproved[] }>(res, 'Failed to list pairing');
}

// ============================================================================
// Sessions API
// ============================================================================

export interface CreateSessionParams {
  session_id?: string;
  title?: string;
  channel?: string;
  user_id?: string;
  model?: string;
}

export async function createSession(params: CreateSessionParams) {
  const res = await request(`${BASE}/sessions/`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error(`Failed to create session: ${res.status}`);
  return res.json();
}

export async function listSessions(limit = 50, offset = 0) {
  const res = await request(`${BASE}/sessions/?limit=${limit}&offset=${offset}`, {
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to list sessions: ${res.status}`);
  return res.json();
}

export async function getSession(sessionId: string) {
  const res = await request(`${BASE}/sessions/${sessionId}`, {
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to get session: ${res.status}`);
  return res.json();
}

export async function deleteSession(sessionId: string) {
  const res = await request(`${BASE}/sessions/${sessionId}`, {
    method: 'DELETE',
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to delete session: ${res.status}`);
  return res.json();
}

export async function appendLocalMessage(
  sessionId: string,
  params: {
    role: 'user' | 'assistant' | 'tool';
    content: string;
    message_id?: string;
    tool_name?: string | null;
  },
) {
  const res = await request(`${BASE}/sessions/${sessionId}/messages/local`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(params),
  });
  return readJson<{ message: { id: string; role: string; content: string; created_at: number } }>(
    res,
    'Failed to persist local message',
  );
}

// ============================================================================
// Message API (SSE Streaming)
// ============================================================================

export interface SendMessageParams {
  message: string;
  channel?: string;
  user_id?: string;
  model?: string;
}

export interface SSEEvent {
  type: string;
  content?: string;
  id?: string;
  name?: string;
  arguments?: Record<string, unknown>;
  tool_call_id?: string;
  result?: unknown;
  error?: string;
  done?: boolean;
  message_id?: string;
  response?: string;
}

export function createMessageStream(
  sessionId: string,
  params: SendMessageParams,
  signal?: AbortSignal
): AsyncGenerator<SSEEvent, void, unknown> {
  return (async function* () {
    const res = await request(`${BASE}/sessions/${sessionId}/messages`, {
      method: 'POST',
      headers: headers(),
      body: JSON.stringify(params),
      signal,
    }, 120_000);

    if (!res.ok) {
      throw new Error(`Failed to send message: ${res.status}`);
    }

    if (!res.body) {
      throw new Error('Message stream was empty');
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    const parseBlock = (block: string): SSEEvent | null => {
      let eventType = 'message';
      const dataLines: string[] = [];

      for (const rawLine of block.split(/\r?\n/)) {
        const line = rawLine.trimEnd();
        if (!line || line.startsWith(':')) continue;
        if (line.startsWith('event:')) {
          eventType = line.slice(6).trim();
        } else if (line.startsWith('data:')) {
          dataLines.push(line.slice(5).trimStart());
        }
      }

      if (dataLines.length === 0) return null;

      try {
        const data = JSON.parse(dataLines.join('\n')) as SSEEvent;
        return {
          ...data,
          type: data.type || eventType,
        };
      } catch {
        return null;
      }
    };

    while (true) {
      const { done, value } = await reader.read();
      if (done) {
        buffer += decoder.decode();
        if (buffer.trim()) {
          const parsed = parseBlock(buffer);
          if (parsed) yield parsed;
        }
        break;
      }

      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split(/\r?\n\r?\n/);
      buffer = blocks.pop() ?? '';

      for (const block of blocks) {
        const event = parseBlock(block);
        if (!event) continue;
        yield event;
        if (event.type === 'done' || event.type === 'error') {
          return;
        }
      }
    }
  })();
}

// ============================================================================
// Memory API
// ============================================================================

export interface MemoryEntry {
  key: string;
  value: string;
  source?: string;
  tags?: string[] | null;
  updated_at: number;
}

export async function listMemory(limit = 100, category?: string) {
  const query = new URLSearchParams({ limit: String(limit) });
  if (category) query.set('category', category);
  const res = await request(`${BASE}/memory/?${query.toString()}`, {
    headers: headers(),
  });
  return readJson<{ memory: MemoryEntry[] }>(res, 'Failed to list memory');
}

export async function queryMemory(query: string) {
  const res = await request(`${BASE}/memory/query`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({ query }),
  });
  return readJson<{ results: MemoryEntry[] }>(res, 'Failed to query memory');
}

export async function writeMemory(key: string, value: string, source = 'user') {
  const res = await request(`${BASE}/memory/`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({ key, value, source }),
  });
  return readJson<{ ok: boolean }>(res, 'Failed to write memory');
}

export async function deleteMemory(memoryId: string) {
  const res = await request(`${BASE}/memory/${encodeURIComponent(memoryId)}`, {
    method: 'DELETE',
    headers: headers(),
  });
  return readJson<{ ok: boolean; memory_id: string }>(res, 'Failed to delete memory');
}

// ============================================================================
// Goals API
// ============================================================================

export interface CreateGoalParams {
  title: string;
  goal_text: string;
  criteria?: string[];
}

export interface GoalAgentResponse {
  ok: boolean;
  goal_id: string;
  status: string;
  goal?: unknown;
}

export async function createGoal(params: CreateGoalParams) {
  const res = await request(`${BASE}/goals/`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error(`Failed to create goal: ${res.status}`);
  return res.json();
}

export async function startGoalAgent(params: CreateGoalParams): Promise<GoalAgentResponse> {
  const res = await request(`${BASE}/goals/agent`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(params),
  }, 30_000);
  return readJson<GoalAgentResponse>(res, 'Failed to start goal agent');
}

export async function listGoals(status?: string) {
  const url = status ? `${BASE}/goals/?status=${status}` : `${BASE}/goals/`;
  const res = await request(url, {
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to list goals: ${res.status}`);
  return res.json();
}

export async function getGoal(goalId: string) {
  const res = await request(`${BASE}/goals/${goalId}`, {
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to get goal: ${res.status}`);
  return res.json();
}

export async function stopGoal(goalId: string) {
  const res = await request(`${BASE}/goals/${goalId}/stop`, {
    method: 'POST',
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to stop goal: ${res.status}`);
  return res.json();
}

export async function restartGoal(goalId: string) {
  const res = await request(`${BASE}/goals/${goalId}/restart`, {
    method: 'POST',
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to restart goal: ${res.status}`);
  return res.json();
}

export async function checkGoal(goalId: string) {
  const res = await request(`${BASE}/goals/${goalId}/check`, {
    method: 'POST',
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to check goal: ${res.status}`);
  return res.json();
}

export async function evalGoal(goalId: string) {
  const res = await request(`${BASE}/goals/${goalId}/eval`, {
    method: 'POST',
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to evaluate goal: ${res.status}`);
  return res.json();
}

// ============================================================================
// Skills API
// ============================================================================

export interface Skill {
  id: string;
  name: string;
  description?: string | null;
  category?: string;
}

export async function listSkills() {
  const res = await request(`${BASE}/skills/`, {
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to list skills: ${res.status}`);
  return res.json();
}

export async function loadSkill(skillId: string) {
  const res = await request(`${BASE}/skills/${skillId}/load`, {
    method: 'POST',
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to load skill: ${res.status}`);
  return res.json();
}

// ============================================================================
// Runtime / Safety API
// ============================================================================

export interface HeartbeatStatusResponse {
  status: string;
  checked_at?: number;
}

export async function heartbeatStatus() {
  const res = await request(`${BASE}/heartbeat/status`, {
    headers: headers(),
  });
  return readJson<HeartbeatStatusResponse>(res, 'Failed to load heartbeat status');
}

export async function triggerHeartbeat() {
  const res = await request(`${BASE}/heartbeat/trigger`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({}),
  });
  return readJson<{ ok: boolean }>(res, 'Failed to trigger heartbeat');
}

export interface AuditSummaryResponse {
  period_days: number;
  green: number;
  yellow: number;
  red: number;
}

export interface AuditEvent {
  id: number;
  timestamp: number;
  level: string;
  command?: string | null;
  action?: string | null;
  result?: string | null;
}

export async function auditSummary(days = 7) {
  const res = await request(`${BASE}/audit/summary?days=${days}`, {
    headers: headers(),
  });
  return readJson<AuditSummaryResponse>(res, 'Failed to load audit summary');
}

export async function auditRecent(limit = 20, level?: string) {
  const query = new URLSearchParams({ limit: String(limit) });
  if (level) query.set('level', level);
  const res = await request(`${BASE}/audit/?${query.toString()}`, {
    headers: headers(),
  });
  return readJson<{ events: AuditEvent[] }>(res, 'Failed to load audit events');
}

// ============================================================================
// Health API
// ============================================================================

export interface HealthResponse {
  status: 'ok' | 'degraded' | 'offline';
  daemon?: 'connected' | 'disconnected';
  gateway?: string;
  daemon_version?: string;
}

export async function healthCheck(): Promise<HealthResponse> {
  try {
    const res = await request(`${BASE}/health`, {}, 2_000);
    if (!res.ok) return { status: 'offline' };
    return res.json();
  } catch {
    return { status: 'offline' };
  }
}
