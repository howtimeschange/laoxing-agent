// Session types
export interface Session {
  session_id: string;
  title: string;
  updated_at: number;
  created_at?: number;
}

export interface Message {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  timestamp: number;
  tool_calls?: ToolCall[];
  tool_results?: ToolResult[];
}

export interface ToolCall {
  id: string;
  name: string;
  arguments: Record<string, unknown>;
}

export interface ToolResult {
  id: string;
  tool_call_id: string;
  result: unknown;
  error?: string;
}

// Goal types
export interface Goal {
  id: string;
  title: string;
  goal_text: string;
  criteria: string;
  status: 'pending' | 'active' | 'completed' | 'failed' | 'stopped';
  created_at: number;
  updated_at: number;
  events?: GoalEvent[];
}

export interface GoalEvent {
  id: string;
  goal_id: string;
  type: 'started' | 'progress' | 'completed' | 'failed' | 'stopped';
  message: string;
  timestamp: number;
}

// SSE Event types
export interface SSEChunkEvent {
  type: 'chunk';
  content: string;
}

export interface SSEToolCallEvent {
  type: 'tool_call';
  id: string;
  name: string;
  arguments: Record<string, unknown>;
}

export interface SSEToolResultEvent {
  type: 'tool_result';
  id: string;
  tool_call_id: string;
  result: unknown;
  error?: string;
}

export interface SSEDoneEvent {
  type: 'done';
  message_id: string;
  response?: unknown;
}

export interface SSEErrorEvent {
  type: 'error';
  error: string;
}

export type SSEEvent = SSEChunkEvent | SSEToolCallEvent | SSEToolResultEvent | SSEDoneEvent | SSEErrorEvent;

// Health status
export interface HealthStatus {
  status: 'ok' | 'degraded' | 'offline';
  daemon_version?: string;
  uptime?: number;
}

// API Response types
export interface SessionListResponse {
  sessions: Session[];
  total?: number;
}

export interface SessionDetailResponse {
  session: Session;
  messages: Message[];
}
