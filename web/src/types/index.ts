// Session types
export interface Session {
  id: string;
  session_id: string;
  title?: string | null;
  updated_at: number;
  created_at: number;
  channel?: string;
  user_id?: string;
  model?: string;
}

export interface Message {
  id: string;
  role: 'user' | 'assistant' | 'tool' | 'system';
  content: string;
  timestamp?: number;
  created_at?: number;
  tool_name?: string | null;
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
  criteria: string[];
  status: 'active' | 'paused' | 'completed' | 'failed' | 'stopped';
  current_version: string;
  subagent_count?: number;
  total_tokens?: number;
  created_at: number;
  updated_at: number;
  completed_at?: number | null;
  events?: GoalEvent[];
}

export interface GoalEvent {
  id?: string | number;
  goal_id: string;
  event_type: 'started' | 'progress' | 'completed' | 'failed' | 'stopped' | string;
  details?: Record<string, unknown> | null;
  created_at: number;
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
  message_id?: string;
  response?: string;
}

export interface SSEErrorEvent {
  type: 'error';
  error: string;
}

export type SSEEvent = SSEChunkEvent | SSEToolCallEvent | SSEToolResultEvent | SSEDoneEvent | SSEErrorEvent;

// Health status
export interface HealthStatus {
  status: 'ok' | 'degraded' | 'offline';
  daemon?: 'connected' | 'disconnected';
  gateway?: string;
  daemon_version?: string;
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
