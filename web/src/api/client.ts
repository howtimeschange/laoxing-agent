/**
 * Aegis API Client - typed wrapper around gateway REST/SSE endpoints.
 */

const BASE = '/api';

function headers() {
  return {
    'Content-Type': 'application/json',
  };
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
  const res = await fetch(`${BASE}/config`, {
    headers: headers(),
  });
  return readJson<ConfigResponse>(res, 'Failed to load config');
}

export async function listModels(): Promise<ModelsResponse> {
  const res = await fetch(`${BASE}/models`, {
    headers: headers(),
  });
  return readJson<ModelsResponse>(res, 'Failed to list models');
}

export async function updateModel(params: ModelUpdatePayload): Promise<ModelUpdateResponse> {
  const res = await fetch(`${BASE}/model`, {
    method: 'PATCH',
    headers: headers(),
    body: JSON.stringify(params),
  });
  return readJson<ModelUpdateResponse>(res, 'Failed to update model');
}

export async function testModel(params?: ModelUpdatePayload): Promise<ModelTestResult> {
  const res = await fetch(`${BASE}/model/test`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(params || {}),
  });
  return readJson<ModelTestResult>(res, 'Failed to test model');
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
  const res = await fetch(`${BASE}/channels`, {
    headers: headers(),
  });
  return readJson<ChannelsResponse>(res, 'Failed to list channels');
}

export async function updateChannel(channelId: string, params: ChannelUpdatePayload) {
  const res = await fetch(`${BASE}/channels/${encodeURIComponent(channelId)}`, {
    method: 'PATCH',
    headers: headers(),
    body: JSON.stringify(params),
  });
  return readJson<{ ok: boolean; channel: ChannelConfig }>(res, 'Failed to update channel');
}

export async function testChannel(channelId: string): Promise<ChannelTestResult> {
  const res = await fetch(`${BASE}/channels/${encodeURIComponent(channelId)}/test`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({}),
  });
  return readJson<ChannelTestResult>(res, 'Failed to test channel');
}

export async function createPairing(channelId: string, params: { user_id: string; user_name?: string }) {
  const res = await fetch(`${BASE}/channels/${encodeURIComponent(channelId)}/pairing`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(params),
  });
  return readJson<PairingPending>(res, 'Failed to create pairing code');
}

export async function approvePairing(params: { platform: string; code: string }) {
  const res = await fetch(`${BASE}/pairing/approve`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(params),
  });
  return readJson<{ ok: boolean; approved: PairingApproved }>(res, 'Failed to approve pairing code');
}

export async function listPairing(platform?: string) {
  const query = platform ? `?platform=${encodeURIComponent(platform)}` : '';
  const res = await fetch(`${BASE}/pairing${query}`, {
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
  const res = await fetch(`${BASE}/sessions/`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error(`Failed to create session: ${res.status}`);
  return res.json();
}

export async function listSessions(limit = 50, offset = 0) {
  const res = await fetch(`${BASE}/sessions/?limit=${limit}&offset=${offset}`, {
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to list sessions: ${res.status}`);
  return res.json();
}

export async function getSession(sessionId: string) {
  const res = await fetch(`${BASE}/sessions/${sessionId}`, {
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to get session: ${res.status}`);
  return res.json();
}

export async function deleteSession(sessionId: string) {
  const res = await fetch(`${BASE}/sessions/${sessionId}`, {
    method: 'DELETE',
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to delete session: ${res.status}`);
  return res.json();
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
  params: SendMessageParams
): AsyncGenerator<SSEEvent, void, unknown> {
  return (async function* () {
    const res = await fetch(`${BASE}/sessions/${sessionId}/messages`, {
      method: 'POST',
      headers: headers(),
      body: JSON.stringify(params),
    });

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
// Goals API
// ============================================================================

export interface CreateGoalParams {
  title: string;
  goal_text: string;
  criteria?: string[];
}

export async function createGoal(params: CreateGoalParams) {
  const res = await fetch(`${BASE}/goals/`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error(`Failed to create goal: ${res.status}`);
  return res.json();
}

export async function listGoals(status?: string) {
  const url = status ? `${BASE}/goals/?status=${status}` : `${BASE}/goals/`;
  const res = await fetch(url, {
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to list goals: ${res.status}`);
  return res.json();
}

export async function getGoal(goalId: string) {
  const res = await fetch(`${BASE}/goals/${goalId}`, {
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to get goal: ${res.status}`);
  return res.json();
}

export async function stopGoal(goalId: string) {
  const res = await fetch(`${BASE}/goals/${goalId}/stop`, {
    method: 'POST',
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to stop goal: ${res.status}`);
  return res.json();
}

export async function restartGoal(goalId: string) {
  const res = await fetch(`${BASE}/goals/${goalId}/restart`, {
    method: 'POST',
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to restart goal: ${res.status}`);
  return res.json();
}

export async function checkGoal(goalId: string) {
  const res = await fetch(`${BASE}/goals/${goalId}/check`, {
    method: 'POST',
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to check goal: ${res.status}`);
  return res.json();
}

export async function evalGoal(goalId: string) {
  const res = await fetch(`${BASE}/goals/${goalId}/eval`, {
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
  const res = await fetch(`${BASE}/skills/`, {
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to list skills: ${res.status}`);
  return res.json();
}

export async function loadSkill(skillId: string) {
  const res = await fetch(`${BASE}/skills/${skillId}/load`, {
    method: 'POST',
    headers: headers(),
  });
  if (!res.ok) throw new Error(`Failed to load skill: ${res.status}`);
  return res.json();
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
    const res = await fetch(`${BASE}/health`);
    if (!res.ok) return { status: 'offline' };
    return res.json();
  } catch {
    return { status: 'offline' };
  }
}
