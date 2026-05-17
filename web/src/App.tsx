import { useCallback, useEffect, useMemo, useState } from 'react';
import { BrowserRouter, NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import {
  Activity,
  Bot,
  Brain,
  Cable,
  CirclePlus,
  Command,
  Compass,
  Flag,
  Layers3,
  MemoryStick,
  MessageSquare,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Wrench,
} from 'lucide-react';
import {
  auditSummary,
  createSession,
  getConfig,
  heartbeatStatus,
  healthCheck,
  listChannels,
  listGoals,
  listMemory,
  listModels,
  listSessions,
  type AuditSummaryResponse,
  type ChannelConfig,
  type HealthResponse,
  type HeartbeatStatusResponse,
  type MemoryEntry,
  type ModelConfig,
} from '@/api/client';
import { ChatWindow } from '@/components/ChatWindow';
import { GoalPanel } from '@/components/GoalPanel';
import { HealthStatus } from '@/components/HealthStatus';
import { MemoryPanel } from '@/components/MemoryPanel';
import { SettingsPage } from '@/components/SettingsPage';
import { SkillBrowser } from '@/components/SkillBrowser';
import { ChannelsPage } from '@/components/ChannelsPage';
import { ToolsPage } from '@/components/ToolsPage';
import { StatusBadge, LiveRail, MetricTile, RuntimePulse } from '@/components/dashboard/StatusPrimitives';
import { compactNumber, formatRelativeTime, sessionTitle } from '@/lib/format';
import type { Goal, Session, SessionListResponse } from '@/types';

interface AppSnapshot {
  sessions: Session[];
  goals: Goal[];
  channels: ChannelConfig[];
  memory: MemoryEntry[];
  health: HealthResponse;
  model: ModelConfig | null;
  heartbeat: HeartbeatStatusResponse | null;
  audit: AuditSummaryResponse | null;
}

const navItems = [
  { to: '/', label: '工作台', icon: Command },
  { to: '/chat', label: '对话', icon: MessageSquare },
  { to: '/goals', label: '目标', icon: Flag },
  { to: '/memory', label: '记忆', icon: MemoryStick },
  { to: '/skills', label: '技能', icon: Wrench },
  { to: '/tools', label: '工具', icon: Layers3 },
  { to: '/channels', label: '渠道', icon: Cable },
  { to: '/settings', label: '设置', icon: Settings },
];

function Layout() {
  const navigate = useNavigate();
  const location = useLocation();
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [snapshot, setSnapshot] = useState<AppSnapshot>({
    sessions: [],
    goals: [],
    channels: [],
    memory: [],
    health: { status: 'offline' },
    model: null,
    heartbeat: null,
    audit: null,
  });
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const refreshSnapshot = useCallback(async () => {
    setLoadError(null);
    try {
      const [sessionsData, goalsData, channelsData, modelsData, configData, memoryData, healthData, heartbeatData, auditData] =
        await Promise.allSettled([
          listSessions(30, 0),
          listGoals(),
          listChannels(),
          listModels(),
          getConfig(),
          listMemory(12),
          healthCheck(),
          heartbeatStatus(),
          auditSummary(7),
        ]);

      const sessions =
        sessionsData.status === 'fulfilled' ? ((sessionsData.value as SessionListResponse).sessions || []) : [];
      const chatSessions = sessions.filter((session) => session.channel !== 'goal_agent');
      const goals = goalsData.status === 'fulfilled' ? ((goalsData.value.goals || []) as Goal[]) : [];
      const channels = channelsData.status === 'fulfilled' ? channelsData.value.channels || [] : [];
      const memory = memoryData.status === 'fulfilled' ? memoryData.value.memory || [] : [];
      const model =
        configData.status === 'fulfilled'
          ? configData.value.model
          : modelsData.status === 'fulfilled'
            ? modelsData.value.current || null
            : null;

      setSnapshot({
        sessions: chatSessions,
        goals,
        channels,
        memory,
        health: healthData.status === 'fulfilled' ? healthData.value : { status: 'offline' },
        model,
        heartbeat: heartbeatData.status === 'fulfilled' ? heartbeatData.value : null,
        audit: auditData.status === 'fulfilled' ? auditData.value : null,
      });

      setActiveSessionId((current) => current || chatSessions[0]?.session_id || chatSessions[0]?.id || null);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : '加载 Aegis 状态失败');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshSnapshot();
    const interval = window.setInterval(refreshSnapshot, 30_000);
    return () => window.clearInterval(interval);
  }, [refreshSnapshot]);

  const handleNewSession = async () => {
    const title = `对话 ${new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}`;
    const data = await createSession({ title, channel: 'web', model: snapshot.model?.default || 'default' });
    const session = data.session || data;
    const nextId = session.session_id || session.id;
    await refreshSnapshot();
    setActiveSessionId(nextId);
    navigate('/chat');
  };

  const handleSelectSession = (sessionId: string) => {
    setActiveSessionId(sessionId);
    navigate('/chat');
  };

  const pageTitle = useMemo(() => {
    const current = navItems.find((item) => item.to === location.pathname);
    return current?.label || '工作台';
  }, [location.pathname]);

  return (
    <div className="aegis-app flex h-screen overflow-hidden text-[var(--ink)]">
      <aside className="hidden w-[276px] shrink-0 border-r border-[var(--hairline)] bg-[rgba(247,247,244,0.94)] p-4 lg:flex lg:flex-col">
        <div className="flex items-center gap-3 px-2 py-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[var(--ink)] text-[var(--canvas)]">
            <ShieldCheck size={20} />
          </div>
          <div>
            <h1 className="text-lg font-semibold leading-tight">Aegis</h1>
            <p className="text-xs text-[var(--muted)]">私有 AI Agent 系统</p>
          </div>
        </div>

        <button type="button" onClick={handleNewSession} className="btn btn-primary mt-5 w-full">
          <CirclePlus size={17} />
          新建运行
        </button>

        <nav className="mt-6 space-y-1">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `flex min-h-10 items-center gap-3 rounded-lg px-3 text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-[var(--ink)] text-[var(--canvas)]'
                    : 'text-[var(--body)] hover:bg-[var(--surface)] hover:text-[var(--ink)]'
                }`
              }
            >
              <item.icon size={17} />
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="mt-7 min-h-0">
          <div className="mb-3 flex items-center justify-between px-1">
            <span className="label">最近会话</span>
            <Search size={14} className="text-[var(--muted-soft)]" />
          </div>
          <div className="space-y-1">
            {snapshot.sessions.slice(0, 8).map((session) => {
              const id = session.session_id || session.id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => handleSelectSession(id)}
                  className={`w-full rounded-lg border px-3 py-2 text-left transition-colors ${
                    activeSessionId === id
                      ? 'border-[var(--primary)] bg-[#fff2ec]'
                      : 'border-transparent hover:border-[var(--hairline)] hover:bg-[var(--surface)]'
                  }`}
                >
                  <div className="truncate text-sm font-medium text-[var(--ink)]">{sessionTitle(session.title)}</div>
                  <div className="mt-1 text-xs text-[var(--muted)]">{formatRelativeTime(session.updated_at)}</div>
                </button>
              );
            })}
            {snapshot.sessions.length === 0 && (
              <div className="rounded-lg border border-dashed border-[var(--hairline-strong)] px-3 py-6 text-center text-sm text-[var(--muted)]">
                暂无会话
              </div>
            )}
          </div>
        </div>

        <div className="mt-auto rounded-lg border border-[var(--hairline)] bg-[var(--surface)] p-4">
          <div className="mb-3 flex items-center justify-between">
            <span className="label">Runtime</span>
            <HealthStatus compact />
          </div>
          <div className="text-sm text-[var(--body)]">
            {snapshot.model?.default || '未配置模型'}
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex min-h-16 items-center justify-between border-b border-[var(--hairline)] bg-[rgba(250,250,247,0.92)] px-4 backdrop-blur md:px-7">
          <div className="flex min-w-0 items-center gap-4">
            <div className="lg:hidden">
              <Bot size={22} />
            </div>
            <div className="min-w-0">
              <div className="text-xs font-semibold uppercase tracking-[0.08em] text-[var(--muted)]">老邢 Agent</div>
              <div className="truncate text-lg font-normal tracking-[-0.01em]">{pageTitle}</div>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className="hidden sm:block">
              <RuntimePulse ok={snapshot.health.status !== 'offline'} />
            </div>
            <StatusBadge
              status={snapshot.model?.api_key_set ? 'configured' : 'missing'}
              label={snapshot.model?.api_key_set ? '模型已就绪' : '缺少密钥'}
            />
          </div>
        </header>

        {loadError && (
          <div className="border-b border-[#efbdca] bg-[#f8e3e8] px-6 py-2 text-sm text-[var(--error)]">{loadError}</div>
        )}

        <div className="flex min-h-0 flex-1 flex-col overflow-hidden pb-[74px] lg:pb-0">
          <Routes>
            <Route
              path="/"
              element={
                <CommandCenter
                  snapshot={snapshot}
                  isLoading={isLoading}
                  onNewSession={handleNewSession}
                  onOpenSession={handleSelectSession}
                />
              }
            />
            <Route
              path="/chat"
              element={
                activeSessionId ? (
                  <ChatWindow sessionId={activeSessionId} onNewSession={handleNewSession} sessions={snapshot.sessions} />
                ) : (
                  <CommandCenter
                    snapshot={snapshot}
                    isLoading={isLoading}
                    onNewSession={handleNewSession}
                    onOpenSession={handleSelectSession}
                  />
                )
              }
            />
            <Route path="/goals" element={<GoalPanel />} />
            <Route path="/memory" element={<MemoryPanel />} />
            <Route path="/skills" element={<SkillBrowser />} />
            <Route path="/tools" element={<ToolsPage />} />
            <Route path="/channels" element={<ChannelsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Routes>
        </div>

        <nav className="fixed inset-x-3 bottom-3 z-30 grid grid-cols-8 rounded-xl border border-[var(--hairline)] bg-[rgba(255,255,255,0.94)] p-1 shadow-[0_12px_36px_rgba(38,37,30,0.16)] backdrop-blur lg:hidden">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `flex min-h-12 flex-col items-center justify-center gap-1 rounded-lg text-[10px] font-medium transition-colors ${
                  isActive ? 'bg-[var(--ink)] text-[var(--canvas)]' : 'text-[var(--body)]'
                }`
              }
              aria-label={item.label}
            >
              <item.icon size={16} />
              <span className="hidden min-[430px]:inline">{item.label}</span>
            </NavLink>
          ))}
        </nav>
      </div>
    </div>
  );
}

function CommandCenter({
  snapshot,
  isLoading,
  onNewSession,
  onOpenSession,
}: {
  snapshot: AppSnapshot;
  isLoading: boolean;
  onNewSession: () => void;
  onOpenSession: (sessionId: string) => void;
}) {
  const activeGoals = snapshot.goals.filter((goal) => goal.status === 'active');
  const configuredChannels = snapshot.channels.filter((channel) => channel.configured || channel.enabled);
  const latestSession = snapshot.sessions[0];

  return (
    <main className="min-h-0 flex-1 overflow-y-auto p-4 md:p-7">
      <section className="grid gap-5 xl:grid-cols-[minmax(0,1.15fr)_360px]">
        <div className="surface soft-shadow overflow-hidden">
          <div className="border-b border-[var(--hairline)] bg-[var(--canvas-soft)] p-6 md:p-8">
            <div className="flex flex-wrap items-start justify-between gap-6">
              <div>
                <div className="mb-8 flex items-center gap-3">
                  <Sparkles size={18} className="text-[var(--primary)]" />
                  <span className="label">Agent 指令台</span>
                </div>
                <h2 className="max-w-3xl text-[40px] font-normal leading-[1.08] tracking-[-0.02em] text-[var(--ink)] md:text-[56px]">
                  在一个可观察的控制台里运行你的私有 Agent。
                </h2>
                <p className="mt-6 max-w-2xl text-base leading-7 text-[var(--body)]">
                  对话、目标模式、模型配置、渠道配对、长期记忆、技能和安全审计，都集中在这里管理。
                </p>
              </div>
              <button type="button" onClick={onNewSession} className="btn btn-primary">
                <MessageSquare size={17} />
                开始对话
              </button>
            </div>
          </div>

          <div className="grid border-b border-[var(--hairline)] md:grid-cols-4">
            <MetricTile
              label="会话"
              value={isLoading ? '...' : snapshot.sessions.length}
              detail={latestSession ? formatRelativeTime(latestSession.updated_at) : '暂无'}
              tone="orange"
            />
            <MetricTile label="活跃目标" value={activeGoals.length} detail={`共 ${snapshot.goals.length} 个`} tone="green" />
            <MetricTile label="记忆" value={compactNumber(snapshot.memory.length)} detail="已加载最近记录" tone="blue" />
            <MetricTile label="渠道" value={configuredChannels.length} detail={`已注册 ${snapshot.channels.length} 个`} tone="lavender" />
          </div>

          <div className="grid gap-0 lg:grid-cols-[minmax(0,1fr)_310px]">
            <div className="border-r border-[var(--hairline)] p-6">
              <div className="mb-5 flex items-center justify-between">
                <div>
                  <h3 className="text-lg font-semibold">最近执行</h3>
                  <p className="mt-1 text-sm text-[var(--body)]">一眼查看会话、目标循环和工具活动。</p>
                </div>
                <LiveRail
                  items={[
                    { label: '思考', tone: 'thinking' },
                    { label: '读取', tone: 'read' },
                    { label: '编辑', tone: 'edit' },
                    { label: '完成', tone: 'done' },
                  ]}
                />
              </div>

              <div className="space-y-2">
                {snapshot.sessions.slice(0, 5).map((session) => {
                  const id = session.session_id || session.id;
                  return (
                    <button
                      key={id}
                      type="button"
                      onClick={() => onOpenSession(id)}
                      className="grid w-full grid-cols-[1fr_auto] items-center gap-3 rounded-lg border border-[var(--hairline)] bg-[var(--surface)] p-4 text-left hover:border-[var(--primary)]"
                    >
                      <div className="min-w-0">
                        <div className="truncate text-sm font-semibold text-[var(--ink)]">{sessionTitle(session.title)}</div>
                        <div className="mt-1 text-xs text-[var(--muted)]">
                          {session.channel || 'web'} / {session.model || snapshot.model?.default || 'default'}
                        </div>
                      </div>
                      <div className="text-xs text-[var(--muted)]">{formatRelativeTime(session.updated_at)}</div>
                    </button>
                  );
                })}
                {snapshot.sessions.length === 0 && (
                  <div className="rounded-lg border border-dashed border-[var(--hairline-strong)] p-8 text-center text-sm text-[var(--muted)]">
                    还没有会话。
                  </div>
                )}
              </div>
            </div>

            <aside className="space-y-4 bg-[var(--canvas-soft)] p-6">
              <div>
                <div className="label">模型中枢</div>
                <div className="mt-3 rounded-lg bg-[var(--surface)] p-4">
                  <div className="text-sm font-semibold text-[var(--ink)]">{snapshot.model?.default || '未配置模型'}</div>
                  <div className="mt-2 text-xs leading-5 text-[var(--body)]">
                    {snapshot.model?.provider || '缺少 provider'} / {snapshot.model?.api_mode || '缺少模式'}
                  </div>
                </div>
              </div>

              <div>
                <div className="label">心跳</div>
                <div className="mt-3 flex items-center justify-between rounded-lg bg-[var(--surface)] p-4">
                  <span className="text-sm text-[var(--body)]">{snapshot.heartbeat?.status || '未知'}</span>
                  <Activity size={16} className="text-[var(--primary)]" />
                </div>
              </div>

              <div>
                <div className="label">安全审计</div>
                <div className="mt-3 grid grid-cols-3 gap-2">
                  <MiniAudit label="绿色" value={snapshot.audit?.green || 0} tone="bg-[#e6f2ea]" />
                  <MiniAudit label="黄色" value={snapshot.audit?.yellow || 0} tone="bg-[#fbefd8]" />
                  <MiniAudit label="红色" value={snapshot.audit?.red || 0} tone="bg-[#f8e3e8]" />
                </div>
              </div>
            </aside>
          </div>
        </div>

        <aside className="space-y-5">
          <div className="surface p-5">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-lg font-semibold">目标模式</h3>
              <Flag size={17} className="text-[var(--primary)]" />
            </div>
            <div className="space-y-3">
              {snapshot.goals.slice(0, 4).map((goal) => (
                <div key={goal.id} className="rounded-lg border border-[var(--hairline)] bg-[var(--canvas-soft)] p-3">
                  <div className="flex items-center justify-between gap-3">
                    <div className="truncate text-sm font-semibold">{goal.title}</div>
                    <StatusBadge status={goal.status} />
                  </div>
                  <p className="mt-2 line-clamp-2 text-xs leading-5 text-[var(--body)]">{goal.goal_text}</p>
                </div>
              ))}
              {snapshot.goals.length === 0 && <p className="text-sm text-[var(--muted)]">还没有创建目标。</p>}
            </div>
          </div>

          <div className="surface p-5">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-lg font-semibold">能力地图</h3>
              <Layers3 size={17} className="text-[var(--primary)]" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Capability icon={<MessageSquare size={16} />} label="流式对话" />
              <Capability icon={<Brain size={16} />} label="写入记忆" />
              <Capability icon={<Compass size={16} />} label="目标循环" />
              <Capability icon={<Cable size={16} />} label="渠道配对" />
            </div>
          </div>
        </aside>
      </section>
    </main>
  );
}

function MiniAudit({ label, value, tone }: { label: string; value: number; tone: string }) {
  return (
    <div className={`rounded-lg p-3 text-center ${tone}`}>
      <div className="text-lg font-semibold">{value}</div>
      <div className="mt-1 text-[11px] text-[var(--body)]">{label}</div>
    </div>
  );
}

function Capability({ icon, label }: { icon: React.ReactNode; label: string }) {
  return (
    <div className="flex min-h-16 flex-col justify-between rounded-lg border border-[var(--hairline)] bg-[var(--canvas-soft)] p-3 text-sm">
      <span className="text-[var(--primary)]">{icon}</span>
      <span className="text-[var(--body)]">{label}</span>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <Layout />
    </BrowserRouter>
  );
}
