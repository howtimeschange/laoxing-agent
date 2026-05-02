/**
 * Aegis API Client - typed wrapper around gateway REST/SSE endpoints.
 */

const BASE = '/api';

function headers() {
  return {
    'Content-Type': 'application/json',
  };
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
  response?: unknown;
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

    const reader = res.body!.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() ?? '';

      let eventType = 'message';
      let eventData = '';

      for (let i = 0; i < lines.length; i++) {
        const line = lines[i];
        if (line.startsWith('event:')) {
          eventType = line.slice(6).trim();
        } else if (line.startsWith('data:')) {
          eventData = line.slice(5).trim();
          // Found complete event
          if (eventType && eventData) {
            try {
              const data = JSON.parse(eventData) as SSEEvent;
              yield { ...data, eventType } as SSEEvent & { eventType: string };
              if (eventType === 'done' || eventType === 'error') {
                return;
              }
            } catch {
              // Skip malformed JSON
            }
          }
          eventType = 'message';
          eventData = '';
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
  criteria?: string;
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

// ============================================================================
// Skills API
// ============================================================================

export interface Skill {
  id: string;
  name: string;
  description: string;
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
  daemon_version?: string;
  uptime?: number;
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
