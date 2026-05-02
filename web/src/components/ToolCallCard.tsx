import type { ToolCall, ToolResult } from '@/types';

interface ToolCallCardProps {
  toolCall: ToolCall;
  result?: ToolResult;
  isStreaming?: boolean;
}

export function ToolCallCard({ toolCall, result, isStreaming }: ToolCallCardProps) {
  return (
    <div className="bg-[#1e2a38] border border-[#2a2a2a] rounded-lg p-4 my-2">
      <div className="flex items-center gap-2 mb-2">
        <span className="text-xs font-mono px-2 py-1 bg-blue-500/20 text-blue-400 rounded">
          {toolCall.name}
        </span>
        {isStreaming && (
          <span className="text-xs text-gray-400 animate-pulse">Running...</span>
        )}
      </div>
      
      {Object.keys(toolCall.arguments).length > 0 && (
        <div className="mb-3">
          <p className="text-xs text-gray-500 mb-1">Arguments:</p>
          <pre className="text-xs bg-[#0f0f0f] p-2 rounded overflow-x-auto text-gray-300">
            {JSON.stringify(toolCall.arguments, null, 2)}
          </pre>
        </div>
      )}

      {result && (
        <div>
          <p className="text-xs text-gray-500 mb-1">
            {result.error ? 'Error:' : 'Result:'}
          </p>
          <pre className={`text-xs bg-[#0f0f0f] p-2 rounded overflow-x-auto ${
            result.error ? 'text-red-400' : 'text-green-400'
          }`}>
            {result.error || JSON.stringify(result.result, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
