import { CheckCircle2, Loader2, TerminalSquare } from 'lucide-react';
import type { ToolCall, ToolResult } from '@/types';

interface ToolCallCardProps {
  toolCall: ToolCall;
  result?: ToolResult;
  isStreaming?: boolean;
}

export function ToolCallCard({ toolCall, result, isStreaming }: ToolCallCardProps) {
  return (
    <div className="overflow-hidden rounded-lg border border-[var(--hairline)] bg-[var(--canvas-soft)]">
      <div className="flex items-center justify-between border-b border-[var(--hairline)] px-3 py-2">
        <div className="flex items-center gap-2">
          <TerminalSquare size={15} className="text-[var(--primary)]" />
          <span className="mono text-xs font-medium text-[var(--ink)]">{toolCall.name}</span>
        </div>
        {isStreaming ? (
          <span className="inline-flex items-center gap-1.5 text-xs text-[var(--muted)]">
            <Loader2 size={13} className="animate-spin" />
            运行中
          </span>
        ) : (
          <span className="inline-flex items-center gap-1.5 text-xs text-[var(--success)]">
            <CheckCircle2 size={13} />
            完成
          </span>
        )}
      </div>

      {Object.keys(toolCall.arguments).length > 0 && (
        <div className="border-b border-[var(--hairline)] p-3">
          <div className="label mb-2">参数</div>
          <pre className="mono max-h-44 overflow-auto rounded-md bg-white p-3 text-xs leading-5 text-[var(--body)]">
            {JSON.stringify(toolCall.arguments, null, 2)}
          </pre>
        </div>
      )}

      {result && (
        <div className="p-3">
          <div className="label mb-2">{result.error ? '错误' : '结果'}</div>
          <pre
            className={`mono max-h-56 overflow-auto rounded-md bg-white p-3 text-xs leading-5 ${
              result.error ? 'text-[var(--error)]' : 'text-[var(--body)]'
            }`}
          >
            {result.error || JSON.stringify(result.result, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
