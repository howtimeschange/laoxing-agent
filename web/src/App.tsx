import { useState, useEffect, useCallback } from 'react';
import { BrowserRouter, Routes, Route, useNavigate, useLocation } from 'react-router-dom';
import { Sidebar } from './components/Sidebar';
import { ChatWindow } from './components/ChatWindow';
import { GoalPanel } from './components/GoalPanel';
import { SkillBrowser } from './components/SkillBrowser';
import { HealthStatus } from './components/HealthStatus';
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
      setActiveSessionId(session.session_id);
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
      <p className="text-6xl mb-4">👋</p>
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

function SettingsPage() {
  return (
    <main className="flex-1 flex flex-col bg-[#0f0f0f] p-6">
      <h2 className="text-gray-300 font-medium text-lg mb-6">Settings</h2>
      <div className="bg-[#1a1a1a] border border-[#2a2a2a] rounded-xl p-6 max-w-2xl">
        <h3 className="text-gray-200 font-medium mb-4">About Aegis</h3>
        <p className="text-gray-400 text-sm mb-4">
          Aegis is a personal AI agent built to assist with various tasks.
        </p>
        <div className="space-y-2 text-sm">
          <div className="flex justify-between">
            <span className="text-gray-500">Version</span>
            <span className="text-gray-300">0.1.0</span>
          </div>
        </div>
      </div>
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
