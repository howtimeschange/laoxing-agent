import { useState, useCallback, useEffect, useRef } from 'react';
import { appendLocalMessage, createMessageStream, getSession, startGoalAgent } from '@/api/client';
import type { Message, ToolCall, ToolResult } from '@/types';

interface UseChatOptions {
  sessionId: string;
  onMessageComplete?: (messageId: string) => void;
}

export function useChat({ sessionId, onMessageComplete }: UseChatOptions) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function loadHistory() {
      if (!sessionId) {
        setMessages([]);
        return;
      }

      setIsLoadingHistory(true);
      setError(null);
      try {
        const data = await getSession(sessionId);
        if (cancelled) return;
        const history = (data.messages || []).map((message: Message) => ({
          ...message,
          timestamp: message.timestamp || message.created_at || Date.now(),
        }));
        setMessages(history);
      } catch (err) {
        if (!cancelled) {
          setMessages([]);
          setError(err instanceof Error ? err.message : '加载聊天记录失败');
        }
      } finally {
        if (!cancelled) setIsLoadingHistory(false);
      }
    }

    loadHistory();
    return () => {
      cancelled = true;
    };
  }, [sessionId]);

  const sendMessage = useCallback(
    async (text: string, model?: string) => {
      let goalCommand: ReturnType<typeof parseGoalAgentCommand>;
      try {
        goalCommand = parseGoalAgentCommand(text);
      } catch (err) {
        setError(err instanceof Error ? err.message : '目标命令格式不正确');
        return;
      }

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

      if (goalCommand) {
        try {
          await appendLocalMessage(sessionId, {
            message_id: userMsg.id,
            role: 'user',
            content: text,
          });
          const result = await startGoalAgent(goalCommand);
          const assistantContent = [
            `已启动目标 Agent：**${result.goal_id}**`,
            '',
            `目标：${goalCommand.title}`,
            '',
            '我会在后台持续推进，直到目标达成、失败或被你停止。你可以在「目标」页查看进度和事件。',
          ].join('\n');
          await appendLocalMessage(sessionId, {
            message_id: assistantMsgId,
            role: 'assistant',
            content: assistantContent,
          });
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId
                ? {
                    ...m,
                    content: assistantContent,
                  }
                : m,
            ),
          );
          onMessageComplete?.(assistantMsgId);
        } catch (err) {
          const message = err instanceof Error ? err.message : '启动目标 Agent 失败';
          const assistantContent = `目标 Agent 启动失败：${message}`;
          appendLocalMessage(sessionId, {
            message_id: assistantMsgId,
            role: 'assistant',
            content: assistantContent,
          }).catch(() => undefined);
          setError(message);
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId
                ? {
                    ...m,
                    content: assistantContent,
                  }
                : m,
            ),
          );
        } finally {
          setIsStreaming(false);
        }
        return;
      }

      abortControllerRef.current = new AbortController();

      try {
        const toolCallsMap = new Map<string, ToolCall>();
        const toolResultsMap = new Map<string, ToolResult>();

        for await (const event of createMessageStream(
          sessionId,
          {
            message: text,
            model,
          },
          abortControllerRef.current.signal,
        )) {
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
            if (event.response) {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId && !m.content
                    ? { ...m, content: event.response || '' }
                    : m,
                ),
              );
            }
            onMessageComplete?.(assistantMsgId);
          }
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : '发送消息失败');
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
    isLoadingHistory,
    error,
    sendMessage,
    stopGeneration,
    clearMessages,
    clearError,
  };
}

function parseGoalAgentCommand(text: string) {
  const match = text.match(/^\/goal\s+agent(?:\s+([\s\S]*))?$/i);
  if (!match) return null;

  const rawGoal = (match[1] || '').trim();
  if (!rawGoal) {
    throw new Error('请输入目标内容，例如：/goal agent 完成 README 更新并验证构建');
  }

  const title = rawGoal
    .split(/\r?\n/)
    .map((line) => line.trim())
    .find(Boolean)!
    .replace(/^#+\s*/, '')
    .slice(0, 48);

  return {
    title,
    goal_text: rawGoal,
    criteria: [
      'agent-complete: 目标 Agent 明确输出 GOAL_COMPLETED: true',
    ],
  };
}
