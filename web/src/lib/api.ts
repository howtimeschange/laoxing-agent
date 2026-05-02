/**
 * Aegis API Client — typed wrapper around gateway REST endpoints.
 */

const BASE = "http://127.0.0.1:18792";
const TOKEN = "aegis-dev-token-change-me";

function headers() {
  return {
    "Authorization": `Bearer ${TOKEN}`,
    "Content-Type": "application/json",
  };
}

async function rpc(method: string, params?: Record<string, unknown>) {
  const res = await fetch(`${BASE}/v1/rpc`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ method, params: params || {} }),
  });
  if (!res.ok) throw new Error(`API error ${res.status}`);
  return res.json();
}

// Chat
export async function sendMessage(
  sessionId: string,
  message: string,
  opts?: { channel?: string; user_id?: string; model?: string }
) {
  const res = await fetch(`${BASE}/v1/chat/sessions/${sessionId}/messages`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ message, ...opts }),
  });
  if (!res.ok) throw new Error(`API error ${res.status}`);
  return res;
}

export async function interruptSession(sessionId: string) {
  const res = await fetch(`${BASE}/v1/chat/sessions/${sessionId}/interrupt`, {
    method: "POST",
    headers: headers(),
  });
  return res.json();
}

// Sessions
export async function listSessions(limit = 50, offset = 0) {
  return rpc("session_list", { limit, offset });
}

export async function getSession(sessionId: string) {
  return rpc("session_get", { session_id: sessionId });
}

export async function createSession(title?: string) {
  return rpc("session_create", { title });
}

export async function deleteSession(sessionId: string) {
  return rpc("session_delete", { session_id: sessionId });
}

// Memory
export async function queryMemory(query: string) {
  return rpc("memory_query", { query });
}

export async function writeMemory(key: string, value: string, source = "user") {
  return rpc("memory_write", { key, value, source });
}

// Health
export async function healthCheck() {
  const res = await fetch(`${BASE}/health`);
  return res.json();
}

// SSE stream parser
export async function* streamSSE(
  sessionId: string,
  message: string,
  opts?: { channel?: string; user_id?: string; model?: string }
): AsyncGenerator<{ type: string; content?: string; error?: string; done?: boolean }> {
  const res = await sendMessage(sessionId, message, opts);
  const reader = res.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";

    for (const line of lines) {
      if (line.startsWith("event:") || line.startsWith("data:")) {
        const type = line.startsWith("event:") ? line.slice(6).trim() : "message";
        const dataLineIdx = lines.indexOf(line) + 1;
        if (dataLineIdx < lines.length && lines[dataLineIdx].startsWith("data:")) {
          const data = JSON.parse(lines[dataLineIdx].slice(5));
          if (type === "done" || type === "error") {
            yield { type, done: type === "done", ...data };
            return;
          }
          yield { type, ...data };
        }
      }
    }
  }
}
