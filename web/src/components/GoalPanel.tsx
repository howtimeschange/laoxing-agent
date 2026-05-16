import { FormEvent, useMemo, useState } from 'react';
import { CheckCircle2, Flag, PauseCircle, PlayCircle, RotateCcw, Target } from 'lucide-react';
import { useGoals } from '@/hooks/useGoals';
import { formatDateTime, formatRelativeTime } from '@/lib/format';
import type { Goal } from '@/types';
import { EmptyPanel, MetricTile, SectionHeader, StatusBadge } from './dashboard/StatusPrimitives';

export function GoalPanel() {
  const { goals, isLoading, error, create, stop, restart, check, evaluate, fetchGoals } = useGoals();
  const [showForm, setShowForm] = useState(false);
  const [title, setTitle] = useState('');
  const [goalText, setGoalText] = useState('');
  const [criteria, setCriteria] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  const counts = useMemo(
    () => ({
      active: goals.filter((goal) => goal.status === 'active').length,
      completed: goals.filter((goal) => goal.status === 'completed').length,
      stopped: goals.filter((goal) => goal.status === 'stopped').length,
    }),
    [goals],
  );

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    if (!title.trim() || !goalText.trim()) return;

    const parsedCriteria = criteria
      .split('\n')
      .map((item) => item.trim())
      .filter(Boolean);

    await create({ title, goal_text: goalText, criteria: parsedCriteria });
    setTitle('');
    setGoalText('');
    setCriteria('');
    setShowForm(false);
  };

  const handleFilter = (status: string) => {
    setStatusFilter(status);
    fetchGoals(status || undefined);
  };

  return (
    <main className="min-h-0 flex-1 overflow-y-auto p-4 md:p-7">
      <SectionHeader
        title="目标模式"
        description="创建可持久追踪的目标，查看进度，并让 daemon 的 GoalMaster 做检查和评估循环。"
        action={
          <div className="flex flex-wrap gap-3">
            <select value={statusFilter} onChange={(event) => handleFilter(event.target.value)} className="input w-44">
              <option value="">全部目标</option>
              <option value="active">运行中</option>
              <option value="paused">已暂停</option>
              <option value="completed">已完成</option>
              <option value="stopped">已停止</option>
            </select>
            <button type="button" onClick={() => setShowForm((current) => !current)} className="btn btn-primary">
              <Flag size={16} />
              新建目标
            </button>
          </div>
        }
      />

      <div className="mb-5 grid gap-3 md:grid-cols-3">
        <MetricTile label="运行中" value={counts.active} detail="正在推进的目标" tone="green" />
        <MetricTile label="已完成" value={counts.completed} detail="已达成的目标" tone="blue" />
        <MetricTile label="已停止" value={counts.stopped} detail="手动停止记录" tone="orange" />
      </div>

      {error && (
        <div className="mb-5 rounded-lg border border-[#efbdca] bg-[#f8e3e8] px-4 py-3 text-sm text-[var(--error)]">
          {error}
        </div>
      )}

      {showForm && (
        <form onSubmit={handleCreate} className="surface mb-5 p-5">
          <div className="mb-5">
            <h3 className="text-lg font-semibold">创建目标</h3>
            <p className="mt-1 text-sm text-[var(--body)]">成功标准尽量可验证，后续检查才能给出明确结果。</p>
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            <label>
              <span className="label">标题</span>
              <input value={title} onChange={(event) => setTitle(event.target.value)} className="input mt-2" />
            </label>
            <label>
              <span className="label">成功标准</span>
              <textarea
                value={criteria}
                onChange={(event) => setCriteria(event.target.value)}
                className="input mt-2 min-h-[110px] resize-none"
                placeholder="每行一条标准"
              />
            </label>
            <label className="md:col-span-2">
              <span className="label">目标内容</span>
              <textarea
                value={goalText}
                onChange={(event) => setGoalText(event.target.value)}
                className="input mt-2 min-h-[120px] resize-none"
              />
            </label>
          </div>
          <div className="mt-5 flex gap-3">
            <button type="submit" disabled={!title.trim() || !goalText.trim()} className="btn btn-primary">
              创建
            </button>
            <button type="button" onClick={() => setShowForm(false)} className="btn btn-secondary">
              取消
            </button>
          </div>
        </form>
      )}

      {isLoading && goals.length === 0 ? (
        <EmptyPanel title="正在加载目标" description="从 daemon 读取目标状态。" />
      ) : goals.length === 0 ? (
        <EmptyPanel
          title="还没有目标"
          description="为需要检查点、重启或评估的长任务创建目标。"
          action={
            <button type="button" onClick={() => setShowForm(true)} className="btn btn-primary">
              新建目标
            </button>
          }
        />
      ) : (
        <div className="grid gap-4">
          {goals.map((goal) => (
            <GoalCard
              key={goal.id}
              goal={goal}
              onStop={() => stop(goal.id)}
              onRestart={() => restart(goal.id)}
              onCheck={() => check(goal.id)}
              onEvaluate={() => evaluate(goal.id)}
            />
          ))}
        </div>
      )}
    </main>
  );
}

interface GoalCardProps {
  goal: Goal;
  onStop: () => void;
  onRestart: () => void;
  onCheck: () => void;
  onEvaluate: () => void;
}

function GoalCard({ goal, onStop, onRestart, onCheck, onEvaluate }: GoalCardProps) {
  return (
    <article className="surface overflow-hidden">
      <div className="grid gap-0 lg:grid-cols-[minmax(0,1fr)_260px]">
        <div className="p-5">
          <div className="mb-4 flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0">
              <div className="mb-2 flex items-center gap-2">
                <Target size={16} className="text-[var(--primary)]" />
                <span className="label">目标 {goal.id}</span>
              </div>
              <h3 className="text-xl font-semibold leading-tight">{goal.title}</h3>
              <p className="mt-3 max-w-3xl text-sm leading-6 text-[var(--body)]">{goal.goal_text}</p>
            </div>
            <StatusBadge status={goal.status} />
          </div>

          {goal.criteria.length > 0 && (
            <div className="mt-4 rounded-lg bg-[var(--canvas-soft)] p-4">
              <div className="label mb-3">成功标准</div>
              <ul className="space-y-2 text-sm text-[var(--body)]">
                {goal.criteria.map((item) => (
                  <li key={item} className="flex gap-2">
                    <CheckCircle2 size={15} className="mt-0.5 shrink-0 text-[var(--success)]" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>

        <aside className="border-t border-[var(--hairline)] bg-[var(--canvas-soft)] p-5 lg:border-l lg:border-t-0">
          <dl className="space-y-4 text-sm">
            <div>
              <dt className="label">创建时间</dt>
              <dd className="mt-1 text-[var(--body)]">{formatDateTime(goal.created_at)}</dd>
            </div>
            <div>
              <dt className="label">更新时间</dt>
              <dd className="mt-1 text-[var(--body)]">{formatRelativeTime(goal.updated_at)}</dd>
            </div>
            <div>
              <dt className="label">版本</dt>
              <dd className="mono mt-1 text-xs text-[var(--body)]">{goal.current_version}</dd>
            </div>
          </dl>

          <div className="mt-5 grid grid-cols-2 gap-2">
            <button type="button" onClick={onCheck} className="btn btn-secondary px-3">
              检查
            </button>
            <button type="button" onClick={onEvaluate} className="btn btn-secondary px-3">
              评估
            </button>
            {goal.status === 'active' ? (
              <button type="button" onClick={onStop} className="btn btn-secondary col-span-2 text-[var(--error)]">
                <PauseCircle size={16} />
                停止
              </button>
            ) : (
              <button type="button" onClick={onRestart} className="btn btn-primary col-span-2">
                {goal.status === 'stopped' || goal.status === 'failed' ? <RotateCcw size={16} /> : <PlayCircle size={16} />}
                重启
              </button>
            )}
          </div>
        </aside>
      </div>
    </article>
  );
}
