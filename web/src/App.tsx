import { useState, useEffect, useCallback } from 'react';
import { BrowserRouter, Routes, Route, useNavigate, useLocation } from 'react-router-dom';
import { Sidebar } from './components/Sidebar';
import { ChatWindow } from './components/ChatWindow';
import { GoalPanel } from './components/GoalPanel';
import { SkillBrowser } from './components/SkillBrowser';
import { HealthStatus } from './components/HealthStatus';
import { SettingsPage } from './components/SettingsPage';
import { createSession, listSessions } from '@/api/client';
import type { Session } from '@/types';

function Layout() {
  const navigate = useNavigate();
  const location = useLocation();
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [, setSessions] = useState<Session[]>([]);

  const loadSessions = useCallback(async () => {
    try {
      const data = await listSessions();
      setSessions(data.sessions || []);
    } catch (err) {
      console.error('Failed to load sessions:', err);
    }
  }, []);

  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

  const handleNewSession = async () => {
    try {
      const data = await createSession({ title: 'New conversation' });
      const session = data.session || data;
      await loadSessions();
      setActiveSessionId(session.session_id || session.id);
      navigate('/');
    } catch (err) {
      console.error('Failed to create session:', err);
    }
  };

  const handleSelectSession = (sessionId: string) => {
    setActiveSessionId(sessionId);
    navigate('/');
  };

  const isChatPage = location.pathname === '/';

  return (
    <div className="flex h-screen bg-[#0f0f0f]">
      <Sidebar
        activeSessionId={activeSessionId}
        onSelectSession={handleSelectSession}
        onNewSession={handleNewSession}
      />
      
      <div className="flex-1 flex flex-col overflow-hidden">
        <div className="absolute top-3 right-4 z-10">
          <HealthStatus />
        </div>
        
        <Routes>
          <Route
            path="/"
            element={
              isChatPage && activeSessionId ? (
                <ChatWindow sessionId={activeSessionId} />
      ) : (
        <EmptyState onNewSession={handleNewSession} />
              )
            }
          />
          <Route path="/goals" element={<GoalPanel />} />
          <Route path="/skills" element={<SkillBrowser />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Routes>
      </div>
    </div>
  );
}

function EmptyState({ onNewSession }: { onNewSession: () => void }) {
  return (
    <main className="flex-1 flex flex-col items-center justify-center bg-[#0f0f0f]">
      <h2 className="text-2xl text-gray-300 font-medium mb-2">Welcome to Aegis</h2>
      <p className="text-gray-500 mb-6">Select a session or start a new conversation</p>
      <button
        onClick={onNewSession}
        className="px-6 py-3 bg-blue-600 hover:bg-blue-500 text-white rounded-xl font-medium transition-colors"
      >
        New Chat
      </button>
    </main>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <Layout />
    </BrowserRouter>
  );
}
