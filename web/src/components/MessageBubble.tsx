import type { Message } from '@/types';
import { ToolCallCard } from './ToolCallCard';

interface MessageBubbleProps {
  message: Message;
  isStreaming?: boolean;
}

export function MessageBubble({ message, isStreaming }: MessageBubbleProps) {
  const isUser = message.role === 'user';

  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div
        className={`max-w-[80%] rounded-2xl px-4 py-3 ${
          isUser
            ? 'bg-[#2563eb] text-white'
            : 'bg-[#1f1f1f] text-gray-100'
        }`}
      >
        <div className="text-sm leading-relaxed whitespace-pre-wrap break-words">
          {message.content || (isStreaming ? '思考中...' : '')}
          {isStreaming && !message.content && (
            <span className="inline-block w-2 h-4 bg-gray-400 ml-1 animate-pulse" />
          )}
        </div>

        {message.tool_calls && message.tool_calls.length > 0 && (
          <div className="mt-3 space-y-2">
            {message.tool_calls.map((toolCall) => {
              const result = message.tool_results?.find(
                (r) => r.tool_call_id === toolCall.id
              );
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
  );
}
