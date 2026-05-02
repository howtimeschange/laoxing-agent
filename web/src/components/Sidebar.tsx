import { useState, useEffect } from 'react';
import { listSessions, deleteSession } from '@/api/client';
import type { Session } from '@/types';

interface SidebarProps {
  activeSessionId: string | null;
  onSelectSession: (sessionId: string) => void;
  onNewSession: () => void;
}

export function Sidebar({ activeSessionId, onSelectSession, onNewSession }: SidebarProps) {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [search, setSearch] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  const loadSessions = async () => {
    setIsLoading(true);
    try {
      const data = await listSessions();
      setSessions(data.sessions || []);
    } catch (err) {
      console.error('Failed to load sessions:', err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadSessions();
  }, []);

  const handleDelete = async (e: React.MouseEvent, sessionId: string) => {
    e.stopPropagation();
    if (!confirm('Delete this session?')) return;
    try {
      await deleteSession(sessionId);
      setSessions((prev) => prev.filter((s) => s.session_id !== sessionId));
      if (activeSessionId === sessionId) {
        onSelectSession('');
      }
    } catch (err) {
      console.error('Failed to delete session:', err);
    }
  };

  const filteredSessions = sessions.filter((s) =>
    (s.title || 'New conversation').toLowerCase().includes(search.toLowerCase())
  );

  const formatTime = (timestamp: number) => {
    const date = new Date(timestamp * 1000);
    const now = new Date();
    const diff = now.getTime() - date.getTime();
    
    if (diff < 60000) return 'Just now';
    if (diff < 3600000) return `${Math.floor(diff / 60000)}m ago`;
    if (diff < 86400000) return `${Math.floor(diff / 3600000)}h ago`;
    return date.toLocaleDateString();
  };

  return (
    <aside className="w-64 bg-[#1a1a1a] border-r border-[#2a2a2a] flex flex-col h-full">
      <div className="p-4 border-b border-[#2a2a2a]">
        <h1 className="text-lg font-bold text-blue-400">⚡ Aegis</h1>
        <p className="text-xs text-gray-500 mt-1">Personal AI Agent</p>
      </div>

      <button
        onClick={onNewSession}
        className="m-3 px-3 py-2 bg-blue-600 hover:bg-blue-500 rounded-lg text-sm font-medium transition-colors text-white"
      >
        + New Chat
      </button>

      <div className="px-3 mb-2">
        <input
          type="text"
          placeholder="Search sessions..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-full px-3 py-2 bg-[#0f0f0f] border border-[#2a2a2a] rounded-lg text-sm text-gray-300 placeholder-gray-500 focus:outline-none focus:border-blue-500"
        />
      </div>

      <div className="flex-1 overflow-y-auto">
        {isLoading && sessions.length === 0 ? (
          <div className="p-4 text-center text-gray-500 text-sm">Loading...</div>
        ) : filteredSessions.length === 0 ? (
          <div className="p-4 text-center text-gray-500 text-sm">No sessions</div>
        ) : (
          filteredSessions.map((s) => (
            <div
              key={s.session_id}
              onClick={() => onSelectSession(s.session_id)}
              className={`group relative px-4 py-3 cursor-pointer hover:bg-[#2a2a2a] transition-colors ${
                s.session_id === activeSessionId
                  ? 'bg-[#2a2a2a] border-l-2 border-blue-500'
                  : ''
              }`}
            >
              <div className="flex justify-between items-start">
                <div className="flex-1 min-w-0">
                  <p className={`text-sm truncate ${
                    s.session_id === activeSessionId ? 'text-blue-400' : 'text-gray-300'
                  }`}>
                    {s.title || 'New conversation'}
                  </p>
                  <p className="text-xs text-gray-500 mt-1">
                    {formatTime(s.updated_at)}
                  </p>
                </div>
                <button
                  onClick={(e) => handleDelete(e, s.session_id)}
                  className="opacity-0 group-hover:opacity-100 p-1 text-gray-500 hover:text-red-400 transition-opacity"
                  title="Delete session"
                >
                  ×
                </button>
              </div>
            </div>
          ))
        )}
      </div>
    </aside>
  );
}
