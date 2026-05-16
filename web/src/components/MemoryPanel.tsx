import { FormEvent, useEffect, useMemo, useState } from 'react';
import { Brain, Plus, Search, Trash2 } from 'lucide-react';
import {
  deleteMemory,
  listMemory,
  queryMemory,
  writeMemory,
  type MemoryEntry,
} from '@/api/client';
import { formatRelativeTime } from '@/lib/format';
import { EmptyPanel, SectionHeader, StatusBadge } from './dashboard/StatusPrimitives';

export function MemoryPanel() {
  const [memory, setMemory] = useState<MemoryEntry[]>([]);
  const [results, setResults] = useState<MemoryEntry[] | null>(null);
  const [query, setQuery] = useState('');
  const [key, setKey] = useState('');
  const [value, setValue] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [message, setMessage] = useState<string | null>(null);

  const visibleMemory = results ?? memory;
  const grouped = useMemo(() => {
    return visibleMemory.reduce<Record<string, MemoryEntry[]>>((acc, item) => {
      const category = item.key.includes('.') ? item.key.split('.')[0] : 'general';
      acc[category] = [...(acc[category] || []), item];
      return acc;
    }, {});
  }, [visibleMemory]);

  const load = async () => {
    setIsLoading(true);
    setMessage(null);
    try {
      const data = await listMemory(100);
      setMemory(data.memory || []);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : '加载记忆失败');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleQuery = async (event: FormEvent) => {
    event.preventDefault();
    if (!query.trim()) {
      setResults(null);
      return;
    }
    setMessage(null);
    try {
      const data = await queryMemory(query.trim());
      setResults(data.results || []);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : '搜索记忆失败');
    }
  };

  const handleWrite = async (event: FormEvent) => {
    event.preventDefault();
    if (!key.trim() || !value.trim()) return;
    setMessage(null);
    try {
      await writeMemory(key.trim(), value.trim(), 'user');
      setKey('');
      setValue('');
      setResults(null);
      await load();
      setMessage('记忆已保存。');
    } catch (err) {
      setMessage(err instanceof Error ? err.message : '保存记忆失败');
    }
  };

  const handleDelete = async (memoryKey: string) => {
    setMessage(null);
    try {
      await deleteMemory(memoryKey);
      setMemory((current) => current.filter((item) => item.key !== memoryKey));
      setResults((current) => (current ? current.filter((item) => item.key !== memoryKey) : current));
    } catch (err) {
      setMessage(err instanceof Error ? err.message : '删除记忆失败');
    }
  };

  return (
    <main className="min-h-0 flex-1 overflow-y-auto p-4 md:p-7">
      <SectionHeader
        title="记忆"
        description="查看用户和 Agent 的持久记忆。写入小而明确的记录，daemon 会在未来运行中调用。"
        action={
          <button type="button" onClick={load} className="btn btn-secondary">
            刷新
          </button>
        }
      />

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
        <section className="surface min-h-[520px] p-5">
          <form onSubmit={handleQuery} className="mb-5 flex gap-3">
            <label className="relative flex-1">
              <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                className="input pl-9"
                placeholder="按 key 或内容搜索记忆"
              />
            </label>
            <button type="submit" className="btn btn-primary">
              搜索
            </button>
          </form>

          {message && (
            <div className="mb-4 rounded-lg border border-[var(--hairline)] bg-[var(--canvas-soft)] px-4 py-3 text-sm text-[var(--body)]">
              {message}
            </div>
          )}

          {isLoading ? (
            <EmptyPanel title="正在加载记忆" description="从 daemon 读取持久记录。" />
          ) : visibleMemory.length === 0 ? (
            <EmptyPanel
              title={results ? '没有匹配的记忆' : '还没有记忆'}
              description={results ? '换一个更宽泛的搜索词试试。' : '可以在右侧写入第一条持久记录。'}
            />
          ) : (
            <div className="space-y-6">
              {Object.entries(grouped).map(([category, items]) => (
                <div key={category}>
                  <div className="mb-3 flex items-center gap-2">
                    <Brain size={16} className="text-[var(--primary)]" />
                    <h3 className="text-sm font-semibold uppercase tracking-[0.08em] text-[var(--muted)]">{category}</h3>
                  </div>
                  <div className="grid gap-3">
                    {items.map((item) => (
                      <article key={item.key} className="rounded-lg border border-[var(--hairline)] bg-[var(--surface)] p-4">
                        <div className="flex items-start justify-between gap-4">
                          <div className="min-w-0">
                            <div className="mono truncate text-sm font-medium text-[var(--ink)]">{item.key}</div>
                            <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-[var(--body)]">{item.value}</p>
                          </div>
                          <button
                            type="button"
                            onClick={() => handleDelete(item.key)}
                            className="rounded-md p-2 text-[var(--muted)] hover:bg-[#f8e3e8] hover:text-[var(--error)]"
                            aria-label={`Delete ${item.key}`}
                          >
                            <Trash2 size={16} />
                          </button>
                        </div>
                        <div className="mt-4 flex items-center justify-between border-t border-[var(--hairline-soft)] pt-3">
                          <StatusBadge status={item.source || 'user'} label={item.source || 'user'} />
                          <span className="text-xs text-[var(--muted)]">{formatRelativeTime(item.updated_at)}</span>
                        </div>
                      </article>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <aside className="surface h-fit p-5">
          <div className="mb-5">
            <h3 className="text-lg font-semibold">写入记忆</h3>
            <p className="mt-2 text-sm leading-6 text-[var(--body)]">
              使用稳定 key，例如 <span className="mono">user.name</span> 或 <span className="mono">project.priority</span>。
            </p>
          </div>
          <form onSubmit={handleWrite} className="space-y-4">
            <label className="block">
              <span className="label">Key</span>
              <input
                value={key}
                onChange={(event) => setKey(event.target.value)}
                className="input mt-2"
                placeholder="project.next_step"
              />
            </label>
            <label className="block">
              <span className="label">内容</span>
              <textarea
                value={value}
                onChange={(event) => setValue(event.target.value)}
                className="input mt-2 min-h-[160px] resize-none"
                placeholder="Aegis 需要记住的具体事实。"
              />
            </label>
            <button type="submit" disabled={!key.trim() || !value.trim()} className="btn btn-primary w-full">
              <Plus size={16} />
              保存记忆
            </button>
          </form>
        </aside>
      </div>
    </main>
  );
}
