import { useState, useCallback, useRef } from 'react';
import { createMessageStream } from '@/api/client';
import type { Message, ToolCall, ToolResult } from '@/types';

interface UseChatOptions {
  sessionId: string;
  onMessageComplete?: (messageId: string) => void;
}

export function useChat({ sessionId, onMessageComplete }: UseChatOptions) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  const sendMessage = useCallback(
    async (text: string, model?: string) => {
      // Add user message immediately
      const userMsg: Message = {
        id: crypto.randomUUID(),
        role: 'user',
        content: text,
        timestamp: Date.now(),
      };

      setMessages((prev) => [...prev, userMsg]);
      setIsStreaming(true);
      setError(null);

      // Create assistant message placeholder
      const assistantMsgId = crypto.randomUUID();
      const assistantMsg: Message = {
        id: assistantMsgId,
        role: 'assistant',
        content: '',
        timestamp: Date.now(),
        tool_calls: [],
        tool_results: [],
      };

      setMessages((prev) => [...prev, assistantMsg]);

      abortControllerRef.current = new AbortController();

      try {
        const toolCallsMap = new Map<string, ToolCall>();
        const toolResultsMap = new Map<string, ToolResult>();

        for await (const event of createMessageStream(sessionId, {
          message: text,
          model,
        })) {
          if (event.type === 'chunk' && event.content !== undefined) {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? { ...m, content: m.content + event.content }
                  : m
              )
            );
          } else if (event.type === 'tool_call' && event.id && event.name) {
            const toolCall: ToolCall = {
              id: event.id,
              name: event.name,
              arguments: event.arguments || {},
            };
            toolCallsMap.set(event.id, toolCall);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? { ...m, tool_calls: [...(m.tool_calls || []), toolCall] }
                  : m
              )
            );
          } else if (
            event.type === 'tool_result' &&
            event.id &&
            event.tool_call_id
          ) {
            const toolResult: ToolResult = {
              id: event.id,
              tool_call_id: event.tool_call_id,
              result: event.result,
              error: event.error,
            };
            toolResultsMap.set(event.id, toolResult);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? {
                      ...m,
                      tool_results: [...(m.tool_results || []), toolResult],
                    }
                  : m
              )
            );
          } else if (event.type === 'error' && event.error) {
            setError(event.error);
          } else if (event.type === 'done') {
            onMessageComplete?.(assistantMsgId);
          }
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unknown error');
      } finally {
        setIsStreaming(false);
        abortControllerRef.current = null;
      }
    },
    [sessionId, onMessageComplete]
  );

  const stopGeneration = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      setIsStreaming(false);
    }
  }, []);

  const clearMessages = useCallback(() => {
    setMessages([]);
  }, []);

  const clearError = useCallback(() => {
    setError(null);
  }, []);

  return {
    messages,
    isStreaming,
    error,
    sendMessage,
    stopGeneration,
    clearMessages,
    clearError,
  };
}
