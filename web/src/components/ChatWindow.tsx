import { ChangeEvent, FormEvent, useEffect, useMemo, useRef, useState } from 'react';
import {
  CirclePlus,
  CornerDownLeft,
  FilePlus2,
  ImagePlus,
  Loader2,
  Paperclip,
  PauseCircle,
  Send,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import { listModels, type ModelInfo } from '@/api/client';
import { useChat } from '@/hooks/useChat';
import { sessionTitle } from '@/lib/format';
import type { Session } from '@/types';
import { MessageBubble } from './MessageBubble';
import { EmptyPanel } from './dashboard/StatusPrimitives';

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
  const [attachments, setAttachments] = useState<File[]>([]);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const imageInputRef = useRef<HTMLInputElement>(null);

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
    if ((!input.trim() && attachments.length === 0) || isStreaming) return;

    const text = buildMessagePayload(input.trim(), attachments);
    setInput('');
    setAttachments([]);
    await sendMessage(text, selectedModel);
    inputRef.current?.focus();
  };

  const handleKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      handleSubmit(event);
    }
  };

  const handleFiles = (event: ChangeEvent<HTMLInputElement>) => {
    const selected = Array.from(event.target.files || []);
    if (selected.length > 0) {
      setAttachments((current) => [...current, ...selected].slice(0, 8));
    }
    event.target.value = '';
  };

  const removeAttachment = (index: number) => {
    setAttachments((current) => current.filter((_, itemIndex) => itemIndex !== index));
  };

  return (
    <main className="flex min-h-0 flex-1 overflow-hidden">
      <section className="flex min-h-0 flex-1 flex-col">
        <header className="border-b border-[var(--hairline)] bg-[var(--canvas-soft)] px-4 py-4 md:px-7">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="label">当前会话</div>
              <h2 className="mt-1 text-[26px] font-normal leading-tight tracking-[-0.01em]">
                {sessionTitle(activeSession?.title)}
              </h2>
            </div>
            <div className="flex flex-wrap items-center gap-3">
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
            {attachments.length > 0 && (
              <div className="mb-3 flex flex-wrap gap-2 border-b border-[var(--hairline-soft)] pb-3">
                {attachments.map((file, index) => (
                  <span
                    key={`${file.name}-${file.size}-${index}`}
                    className="inline-flex max-w-full items-center gap-2 rounded-lg border border-[var(--hairline)] bg-[var(--canvas-soft)] px-3 py-1.5 text-xs text-[var(--body)]"
                  >
                    <Paperclip size={13} />
                    <span className="max-w-[220px] truncate">{file.name}</span>
                    <button
                      type="button"
                      onClick={() => removeAttachment(index)}
                      className="text-[var(--muted)] hover:text-[var(--ink)]"
                      aria-label={`移除 ${file.name}`}
                    >
                      <X size={13} />
                    </button>
                  </span>
                ))}
              </div>
            )}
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
              <div className="flex min-w-0 flex-wrap items-center gap-2">
                <label className="relative flex items-center">
                  <select
                    value={selectedModel}
                    onChange={(event) => setSelectedModel(event.target.value)}
                    className="input h-9 min-h-9 w-[280px] appearance-none rounded-lg py-0 pl-3 pr-10 text-xs"
                    aria-label="切换模型"
                  >
                    {models.map((model) => (
                      <option key={model.id} value={model.id}>
                        {model.provider ? `${model.name} (${model.provider})` : model.name}
                      </option>
                    ))}
                  </select>
                  <SlidersHorizontal size={14} className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
                </label>
                <input ref={fileInputRef} type="file" multiple className="hidden" onChange={handleFiles} />
                <input ref={imageInputRef} type="file" multiple accept="image/*" className="hidden" onChange={handleFiles} />
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="icon-btn"
                  title="添加附件"
                  aria-label="添加附件"
                >
                  <FilePlus2 size={16} />
                </button>
                <button
                  type="button"
                  onClick={() => imageInputRef.current?.click()}
                  className="icon-btn"
                  title="添加图片"
                  aria-label="添加图片"
                >
                  <ImagePlus size={16} />
                </button>
                <div className="hidden items-center gap-2 text-xs text-[var(--muted)] md:flex">
                  <CornerDownLeft size={14} />
                  Enter 发送，Shift Enter 换行
                </div>
              </div>
              <button type="submit" disabled={(!input.trim() && attachments.length === 0) || isStreaming} className="btn btn-primary ml-auto">
                {isStreaming ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
                发送
              </button>
            </div>
          </div>
        </form>
      </section>
    </main>
  );
}

function buildMessagePayload(text: string, files: File[]) {
  if (files.length === 0) return text;

  const fileList = files
    .map((file) => `- ${file.name} (${file.type || '未知类型'}, ${formatFileSize(file.size)})`)
    .join('\n');
  const prefix = text || '请查看我添加的附件。';
  return `${prefix}\n\n[附件]\n${fileList}\n\n注：当前前端先把附件元信息加入消息上下文，文件二进制上传将在后端支持后启用。`;
}

function formatFileSize(size: number) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}
