import { FormEvent, useEffect, useMemo, useRef, useState } from 'react';
import { CirclePlus, CornerDownLeft, Loader2, PauseCircle, Send, SlidersHorizontal } from 'lucide-react';
import { listModels, type ModelInfo } from '@/api/client';
import { useChat } from '@/hooks/useChat';
import { formatRelativeTime, sessionTitle } from '@/lib/format';
import type { Session } from '@/types';
import { MessageBubble } from './MessageBubble';
import { EmptyPanel, LiveRail } from './dashboard/StatusPrimitives';

interface ChatWindowProps {
  sessionId: string;
  sessions?: Session[];
  onNewSession?: () => void;
}

export function ChatWindow({ sessionId, sessions = [], onNewSession }: ChatWindowProps) {
  const [input, setInput] = useState('');
  const [selectedModel, setSelectedModel] = useState('default');
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [modelLoadError, setModelLoadError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const { messages, isStreaming, isLoadingHistory, error, sendMessage, stopGeneration, clearError } = useChat({
    sessionId,
  });

  const activeSession = useMemo(
    () => sessions.find((session) => session.session_id === sessionId || session.id === sessionId),
    [sessionId, sessions],
  );

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  useEffect(() => {
    let cancelled = false;

    async function loadModelOptions() {
      setModelLoadError(null);
      try {
        const data = await listModels();
        if (cancelled) return;

        const currentId = data.current?.default || data.current?.model || 'default';
        const nextModels = data.models?.length
          ? data.models
          : [{ id: currentId, name: currentId, provider: data.current?.provider }];

        setModels(nextModels);
        setSelectedModel((current) => (nextModels.some((model) => model.id === current) ? current : currentId));
      } catch (err) {
        if (!cancelled) {
          setModels([{ id: 'default', name: '默认模型' }]);
          setSelectedModel('default');
          setModelLoadError(err instanceof Error ? err.message : '加载模型列表失败');
        }
      }
    }

    loadModelOptions();
    return () => {
      cancelled = true;
    };
  }, []);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!input.trim() || isStreaming) return;

    const text = input.trim();
    setInput('');
    await sendMessage(text, selectedModel);
    inputRef.current?.focus();
  };

  const handleKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      handleSubmit(event);
    }
  };

  return (
    <main className="grid min-h-0 flex-1 grid-cols-1 overflow-hidden xl:grid-cols-[minmax(0,1fr)_330px]">
      <section className="flex min-h-0 flex-col">
        <header className="border-b border-[var(--hairline)] bg-[var(--canvas-soft)] px-4 py-4 md:px-7">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="label">当前会话</div>
              <h2 className="mt-1 text-[26px] font-normal leading-tight tracking-[-0.01em]">
                {sessionTitle(activeSession?.title)}
              </h2>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <label className="relative">
                <SlidersHorizontal size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
                <select
                  value={selectedModel}
                  onChange={(event) => setSelectedModel(event.target.value)}
                  className="input h-10 min-h-10 w-[260px] appearance-none pl-9 pr-8"
                >
                  {models.map((model) => (
                    <option key={model.id} value={model.id}>
                      {model.provider ? `${model.name} (${model.provider})` : model.name}
                    </option>
                  ))}
                </select>
              </label>
              {onNewSession && (
                <button type="button" onClick={onNewSession} className="btn btn-secondary">
                  <CirclePlus size={16} />
                  新建
                </button>
              )}
              {isStreaming && (
                <button type="button" onClick={stopGeneration} className="btn btn-secondary text-[var(--error)]">
                  <PauseCircle size={16} />
                  停止
                </button>
              )}
            </div>
          </div>
        </header>

        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-6 md:px-7">
          {isLoadingHistory ? (
            <EmptyPanel
              title="正在加载聊天记录"
              description="从 daemon 数据库读取这个会话的历史消息。"
            />
          ) : messages.length === 0 ? (
            <EmptyPanel
              title="开始一次私有 Agent 运行"
              description="直接对话，或输入 /goal agent 加目标内容，让 Aegis 在后台持续推进直到完成。"
              action={
                <button type="button" onClick={() => inputRef.current?.focus()} className="btn btn-primary">
                  聚焦输入框
                </button>
              }
            />
          ) : (
            <div className="mx-auto flex max-w-5xl flex-col gap-6">
              {messages.map((message) => (
                <MessageBubble
                  key={message.id}
                  message={message}
                  isStreaming={isStreaming && message.id === messages[messages.length - 1]?.id}
                />
              ))}
            </div>
          )}

          {error && (
            <div className="mx-auto mt-5 max-w-5xl rounded-lg border border-[#efbdca] bg-[#f8e3e8] px-4 py-3 text-sm text-[var(--error)]">
              <span>{error}</span>
              <button type="button" onClick={clearError} className="ml-3 font-medium underline">
                关闭
              </button>
            </div>
          )}

          {modelLoadError && (
            <div className="mx-auto mt-5 max-w-5xl rounded-lg border border-[#e4c98e] bg-[#fbefd8] px-4 py-3 text-sm text-[#9a6117]">
              {modelLoadError}
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <form onSubmit={handleSubmit} className="border-t border-[var(--hairline)] bg-[var(--canvas-soft)] p-4 md:p-5">
          <div className="mx-auto max-w-5xl rounded-xl border border-[var(--hairline)] bg-[var(--surface)] p-3 soft-shadow">
            <textarea
              ref={inputRef}
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="告诉 Aegis 要做什么，或输入 /goal agent <目标> 启动持续目标任务..."
              disabled={isStreaming}
              rows={2}
              className="min-h-[64px] w-full resize-none border-0 bg-transparent px-2 py-2 text-sm leading-6 text-[var(--ink)] placeholder:text-[var(--muted-soft)] focus:outline-none"
            />
            <div className="mt-2 flex items-center justify-between gap-3 border-t border-[var(--hairline-soft)] pt-3">
              <div className="hidden items-center gap-2 text-xs text-[var(--muted)] sm:flex">
                <CornerDownLeft size={14} />
                Enter 发送，Shift Enter 换行
              </div>
              <button type="submit" disabled={!input.trim() || isStreaming} className="btn btn-primary ml-auto">
                {isStreaming ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
                发送
              </button>
            </div>
          </div>
        </form>
      </section>

      <aside className="hidden min-h-0 border-l border-[var(--hairline)] bg-[var(--canvas-soft)] p-5 xl:block">
        <div className="surface p-4">
          <div className="label">运行时间线</div>
          <div className="mt-4">
            <LiveRail
              items={
                isStreaming
                  ? [
                      { label: '思考中', tone: 'thinking' },
                      { label: '读取中', tone: 'read' },
                    ]
                  : [
                      { label: '就绪', tone: 'done' },
                      { label: '工具', tone: 'grep' },
                    ]
              }
            />
          </div>
          <div className="mt-5 rounded-lg bg-[var(--canvas-soft)] p-4 text-sm leading-6 text-[var(--body)]">
            {isStreaming
              ? '正在从 daemon 接收响应。工具调用会记录在助手消息里。'
              : '输入框空闲，可以继续下达下一步指令。'}
          </div>
        </div>

        <div className="surface mt-5 p-4">
          <div className="label">会话历史</div>
          <div className="mt-4 space-y-3">
            {sessions.filter((session) => session.channel !== 'goal_agent').slice(0, 7).map((session) => (
              <div key={session.session_id || session.id} className="rounded-lg border border-[var(--hairline)] bg-white p-3">
                <div className="truncate text-sm font-semibold">{sessionTitle(session.title)}</div>
                <div className="mt-1 text-xs text-[var(--muted)]">{formatRelativeTime(session.updated_at)}</div>
              </div>
            ))}
          </div>
        </div>
      </aside>
    </main>
  );
}
