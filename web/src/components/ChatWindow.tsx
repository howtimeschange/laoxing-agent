import { useState, useRef, useEffect, FormEvent } from 'react';
import { useChat } from '@/hooks/useChat';
import { listModels, type ModelInfo } from '@/api/client';
import { MessageBubble } from './MessageBubble';

interface ChatWindowProps {
  sessionId: string;
}

export function ChatWindow({ sessionId }: ChatWindowProps) {
  const [input, setInput] = useState('');
  const [selectedModel, setSelectedModel] = useState('default');
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [modelLoadError, setModelLoadError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const { messages, isStreaming, error, sendMessage, stopGeneration, clearError } = useChat({
    sessionId,
  });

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
        setSelectedModel((current) => {
          if (nextModels.some((model) => model.id === current)) return current;
          return currentId;
        });
      } catch (err) {
        if (!cancelled) {
          setModels([{ id: 'default', name: 'Default' }]);
          setSelectedModel('default');
          setModelLoadError(err instanceof Error ? err.message : 'Failed to load models');
        }
      }
    }

    loadModelOptions();
    return () => {
      cancelled = true;
    };
  }, []);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!input.trim() || isStreaming) return;
    
    const text = input.trim();
    setInput('');
    await sendMessage(text, selectedModel);
    inputRef.current?.focus();
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e);
    }
  };

  return (
    <main className="flex-1 flex flex-col bg-[#0f0f0f] h-full">
      {/* Header */}
      <header className="border-b border-[#2a2a2a] p-4 flex items-center justify-between bg-[#1a1a1a]">
        <div className="flex items-center gap-4">
          <h2 className="text-gray-300 font-medium">Chat</h2>
          <select
            value={selectedModel}
            onChange={(e) => setSelectedModel(e.target.value)}
            className="bg-[#0f0f0f] border border-[#2a2a2a] text-gray-300 text-sm rounded-lg px-3 py-1.5 focus:outline-none focus:border-blue-500"
          >
            {models.map((m) => (
              <option key={m.id} value={m.id}>
                {m.provider ? `${m.name} (${m.provider})` : m.name}
              </option>
            ))}
          </select>
        </div>
        {isStreaming && (
          <button
            onClick={stopGeneration}
            className="px-3 py-1.5 bg-red-500/20 text-red-400 rounded-lg text-sm hover:bg-red-500/30 transition-colors"
          >
            Stop
          </button>
        )}
      </header>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-6 space-y-4">
        {messages.length === 0 && (
          <div className="text-center text-gray-500 mt-20">
            <p className="text-lg">Start a new conversation</p>
            <p className="text-sm mt-2">Send a message to begin</p>
          </div>
        )}
        
        {messages.map((m) => (
          <MessageBubble
            key={m.id}
            message={m}
            isStreaming={isStreaming && m.id === messages[messages.length - 1]?.id}
          />
        ))}

        {error && (
          <div className="bg-red-500/10 border border-red-500/30 rounded-lg px-4 py-3 text-red-400 text-sm">
            <span>{error}</span>
            <button onClick={clearError} className="ml-3 underline">Dismiss</button>
          </div>
        )}

        {modelLoadError && (
          <div className="bg-yellow-500/10 border border-yellow-500/30 rounded-lg px-4 py-3 text-yellow-300 text-sm">
            <span>{modelLoadError}</span>
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <form onSubmit={handleSubmit} className="border-t border-[#2a2a2a] p-4 bg-[#1a1a1a]">
        <div className="flex gap-3 max-w-4xl mx-auto">
          <textarea
            ref={inputRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Type your message..."
            disabled={isStreaming}
            rows={1}
            className="flex-1 bg-[#0f0f0f] border border-[#2a2a2a] rounded-xl px-4 py-3 text-gray-100 placeholder-gray-500 focus:outline-none focus:border-blue-500 resize-none"
            style={{ maxHeight: '200px' }}
          />
          <button
            type="submit"
            disabled={!input.trim() || isStreaming}
            className="px-6 py-3 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-xl font-medium transition-colors"
          >
            Send
          </button>
        </div>
      </form>
    </main>
  );
}
