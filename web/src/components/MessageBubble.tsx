import { Bot, UserRound } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import rehypeHighlight from 'rehype-highlight';
import remarkGfm from 'remark-gfm';
import type { Message } from '@/types';
import { visibleAssistantContent } from '@/lib/format';
import { ToolCallCard } from './ToolCallCard';

interface MessageBubbleProps {
  message: Message;
  isStreaming?: boolean;
}

export function MessageBubble({ message, isStreaming }: MessageBubbleProps) {
  const isUser = message.role === 'user';
  const content = isUser ? message.content : visibleAssistantContent(message.content);
  const hasTools = Boolean(message.tool_calls?.length || message.tool_results?.length);
  const isEmptyAssistant = !isUser && !content.trim() && !isStreaming;

  return (
    <article className={`flex gap-3 ${isUser ? 'flex-row-reverse' : ''}`}>
      <div
        className={`mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${
          isUser ? 'bg-[var(--primary)] text-white' : 'bg-[var(--ink)] text-[var(--canvas)]'
        }`}
      >
        {isUser ? <UserRound size={16} /> : <Bot size={16} />}
      </div>
      <div className={`max-w-[780px] ${isUser ? 'items-end text-right' : ''}`}>
        <div className="mb-1 text-xs font-medium text-[var(--muted)]">{isUser ? '你' : 'Aegis'}</div>
        <div
          className={`rounded-xl border px-4 py-3 text-left text-sm leading-6 ${
            isUser
              ? 'border-[var(--primary)] bg-[#fff2ec] text-[var(--ink)]'
            : 'border-[var(--hairline)] bg-[var(--surface)] text-[var(--ink)]'
          }`}
        >
          <div className={`markdown-body break-words ${isUser ? 'markdown-user' : ''}`}>
            {content ? (
              <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeHighlight]}>
                {content}
              </ReactMarkdown>
            ) : isEmptyAssistant ? (
              <p className="text-[var(--muted)]">
                {hasTools
                  ? '这一步只记录了工具调用，没有返回可展示文本。'
                  : '本次响应没有返回可展示文本，可能是模型流式响应为空或被中断。'}
              </p>
            ) : (
              isStreaming ? '思考中...' : ''
            )}
            {isStreaming && (
              <span className="ml-1 inline-block h-4 w-2 translate-y-0.5 bg-[var(--primary)] animate-caret" />
            )}
          </div>

          {message.tool_calls && message.tool_calls.length > 0 && (
            <div className="mt-4 space-y-3">
              {message.tool_calls.map((toolCall) => {
                const result = message.tool_results?.find((item) => item.tool_call_id === toolCall.id);
                return (
                  <ToolCallCard
                    key={toolCall.id}
                    toolCall={toolCall}
                    result={result}
                    isStreaming={isStreaming && !result}
                  />
                );
              })}
            </div>
          )}
        </div>
      </div>
    </article>
  );
}
