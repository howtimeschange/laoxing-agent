import { useEffect, useMemo, useState } from 'react';
import { Boxes, Play, RefreshCw, Search, TerminalSquare, Wrench } from 'lucide-react';
import {
  listCommands,
  listTerminalBackends,
  listTools,
  runTerminal,
  type SlashCommandInfo,
  type TerminalBackendInfo,
  type TerminalRunResult,
  type ToolInfo,
  type ToolsetInfo,
} from '@/api/client';
import { EmptyPanel, SectionHeader, StatusBadge } from './dashboard/StatusPrimitives';

export function ToolsPage() {
  const [tools, setTools] = useState<ToolInfo[]>([]);
  const [toolsets, setToolsets] = useState<Record<string, ToolsetInfo>>({});
  const [backends, setBackends] = useState<Record<string, TerminalBackendInfo>>({});
  const [commands, setCommands] = useState<SlashCommandInfo[]>([]);
  const [defaultWorkdir, setDefaultWorkdir] = useState('');
  const [query, setQuery] = useState('');
  const [command, setCommand] = useState('printf aegis');
  const [backend, setBackend] = useState('local');
  const [terminalResult, setTerminalResult] = useState<TerminalRunResult | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isRunning, setIsRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [toolsData, terminalData, commandsData] = await Promise.all([
        listTools(),
        listTerminalBackends(),
        listCommands(),
      ]);
      setTools(toolsData.tools || []);
      setToolsets(toolsData.toolsets || {});
      setBackends(terminalData.backends || {});
      setDefaultWorkdir(terminalData.default_workdir || '');
      setCommands(commandsData.commands || []);
      setBackend((current) => (terminalData.backends?.[current] ? current : 'local'));
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载工具中心失败');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const filteredTools = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return tools;
    return tools.filter(
      (tool) =>
        tool.name.toLowerCase().includes(needle) ||
        (tool.description || '').toLowerCase().includes(needle) ||
        (tool.risk_level || '').toLowerCase().includes(needle),
    );
  }, [query, tools]);

  const toolsetList = useMemo(
    () => Object.values(toolsets).sort((a, b) => b.tools.length - a.tools.length),
    [toolsets],
  );

  const backendList = useMemo(() => Object.values(backends), [backends]);

  const handleRun = async () => {
    if (!command.trim()) return;
    setIsRunning(true);
    setTerminalResult(null);
    setError(null);
    try {
      setTerminalResult(await runTerminal({ command, backend, workdir: defaultWorkdir, timeout: 20 }));
    } catch (err) {
      setError(err instanceof Error ? err.message : '终端命令失败');
    } finally {
      setIsRunning(false);
    }
  };

  return (
    <main className="min-h-0 flex-1 overflow-y-auto p-4 md:p-7">
      <SectionHeader
        title="工具"
        description="查看 Hermes 级工具面、终端后端和统一 slash command。核心工具真实可用，外部依赖工具会明确显示配置状态。"
        action={
          <button type="button" onClick={load} className="btn btn-secondary">
            <RefreshCw size={16} />
            刷新
          </button>
        }
      />

      {error && (
        <div className="mb-5 rounded-lg border border-[#efbdca] bg-[#f8e3e8] px-4 py-3 text-sm text-[var(--error)]">
          {error}
        </div>
      )}

      {isLoading ? (
        <EmptyPanel title="正在加载工具中心" description="从 daemon 读取工具 registry、终端 backend 和命令目录。" />
      ) : (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
          <section className="space-y-5">
            <div className="surface p-5">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="text-xl font-semibold">工具注册表</h3>
                  <p className="mt-1 text-sm text-[var(--body)]">已注册 {tools.length} 个工具，覆盖 {toolsetList.length} 个 toolset。</p>
                </div>
                <label className="relative block w-full max-w-sm">
                  <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
                  <input
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    className="input pl-9"
                    placeholder="搜索工具"
                  />
                </label>
              </div>

              <div className="grid gap-3 md:grid-cols-2 2xl:grid-cols-3">
                {filteredTools.slice(0, 90).map((tool) => (
                  <article key={tool.name} className="rounded-lg border border-[var(--hairline)] bg-[var(--canvas-soft)] p-4">
                    <div className="mb-3 flex items-center justify-between gap-2">
                      <div className="flex min-w-0 items-center gap-2">
                        <Wrench size={15} className="shrink-0 text-[var(--primary)]" />
                        <h4 className="mono truncate text-xs font-semibold text-[var(--ink)]">{tool.name}</h4>
                      </div>
                      <StatusBadge status={tool.risk_level || 'green'} label={tool.risk_level || 'green'} />
                    </div>
                    <p className="line-clamp-3 text-sm leading-6 text-[var(--body)]">{tool.description || '暂无描述。'}</p>
                  </article>
                ))}
              </div>
            </div>

            <div className="surface p-5">
              <div className="mb-4 flex items-center gap-2">
                <Boxes size={17} className="text-[var(--primary)]" />
                <h3 className="text-lg font-semibold">Toolset</h3>
              </div>
              <div className="grid gap-3 md:grid-cols-2">
                {toolsetList.map((toolset) => (
                  <div key={toolset.id} className="rounded-lg border border-[var(--hairline)] bg-[var(--surface)] p-4">
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-semibold">{toolset.id}</span>
                      <span className="text-xs text-[var(--muted)]">{toolset.tools.length} tools</span>
                    </div>
                    <p className="mt-2 line-clamp-2 text-xs leading-5 text-[var(--body)]">{toolset.tools.slice(0, 8).join(', ')}</p>
                  </div>
                ))}
              </div>
            </div>
          </section>

          <aside className="space-y-5">
            <div className="surface p-5">
              <div className="mb-4 flex items-center justify-between">
                <h3 className="text-lg font-semibold">终端 Backend</h3>
                <TerminalSquare size={17} className="text-[var(--primary)]" />
              </div>
              <div className="space-y-3">
                {backendList.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setBackend(item.id)}
                    className={`w-full rounded-lg border p-3 text-left ${
                      backend === item.id ? 'border-[var(--primary)] bg-[#fff2ec]' : 'border-[var(--hairline)] bg-[var(--surface)]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-3">
                      <span className="text-sm font-semibold">{item.name}</span>
                      <StatusBadge status={item.available ? 'ok' : 'planned'} label={item.status} />
                    </div>
                    <p className="mt-2 text-xs leading-5 text-[var(--body)]">{item.description}</p>
                  </button>
                ))}
              </div>

              <div className="mt-5 space-y-3">
                <label>
                  <span className="label">命令</span>
                  <input value={command} onChange={(event) => setCommand(event.target.value)} className="input mt-2" />
                </label>
                <button type="button" onClick={handleRun} disabled={isRunning || !command.trim()} className="btn btn-primary w-full">
                  <Play size={16} />
                  {isRunning ? '运行中...' : '运行'}
                </button>
              </div>

              {terminalResult && (
                <div className="mt-5 overflow-hidden rounded-lg border border-[var(--hairline)]">
                  <div className="flex items-center justify-between border-b border-[var(--hairline)] bg-[var(--canvas-soft)] px-3 py-2">
                    <StatusBadge status={terminalResult.ok ? 'ok' : 'missing'} label={terminalResult.status} />
                    <span className="mono text-xs text-[var(--muted)]">exit {terminalResult.returncode}</span>
                  </div>
                  <pre className="mono max-h-64 overflow-auto bg-white p-3 text-xs leading-5 text-[var(--body)]">
                    {terminalResult.stdout || terminalResult.stderr || '[无输出]'}
                  </pre>
                </div>
              )}
            </div>

            <div className="surface p-5">
              <h3 className="text-lg font-semibold">Slash Commands</h3>
              <div className="mt-4 space-y-2">
                {commands.map((item) => (
                  <div key={item.name} className="rounded-lg border border-[var(--hairline)] bg-[var(--canvas-soft)] p-3">
                    <div className="mono text-xs font-semibold">{item.usage}</div>
                    <div className="mt-2 text-xs leading-5 text-[var(--body)]">{item.summary}</div>
                  </div>
                ))}
              </div>
            </div>
          </aside>
        </div>
      )}
    </main>
  );
}
