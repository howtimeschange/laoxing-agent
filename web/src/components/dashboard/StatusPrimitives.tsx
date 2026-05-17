import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  CircleDashed,
  Radio,
  XCircle,
} from 'lucide-react';
import type { ReactNode } from 'react';

interface StatusBadgeProps {
  status: 'ok' | 'degraded' | 'offline' | 'configured' | 'missing' | 'active' | 'planned' | string;
  label?: string;
}

export function StatusBadge({ status, label }: StatusBadgeProps) {
  const normalized = status.toLowerCase();
  const tone =
    normalized === 'ok' || normalized === 'configured' || normalized === 'active'
      ? 'bg-[#e6f2ea] text-[#1f8a65] border-[#b7d8c3]'
      : normalized === 'degraded' || normalized === 'planned'
        ? 'bg-[#fbefd8] text-[#9a6117] border-[#e4c98e]'
        : 'bg-[#f8e3e8] text-[#cf2d56] border-[#efbdca]';

  const Icon =
    normalized === 'ok' || normalized === 'configured' || normalized === 'active'
      ? CheckCircle2
      : normalized === 'offline' || normalized === 'missing'
        ? XCircle
        : AlertTriangle;

  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${tone}`}>
      <Icon size={13} />
      {label || status}
    </span>
  );
}

interface MetricTileProps {
  label: string;
  value: string | number;
  detail?: string;
  tone?: 'neutral' | 'green' | 'orange' | 'blue' | 'lavender';
}

export function MetricTile({ label, value, detail, tone = 'neutral' }: MetricTileProps) {
  const tones = {
    neutral: 'bg-white',
    green: 'bg-[#f0f7f0]',
    orange: 'bg-[#fff2ec]',
    blue: 'bg-[#eef4fb]',
    lavender: 'bg-[#f4eff9]',
  };

  return (
    <div className={`rounded-lg border border-[var(--hairline)] p-4 ${tones[tone]}`}>
      <div className="label">{label}</div>
      <div className="mt-3 text-2xl font-normal leading-none tracking-[-0.02em] text-[var(--ink)]">{value}</div>
      {detail && <div className="mt-2 text-sm text-[var(--muted)]">{detail}</div>}
    </div>
  );
}

interface SectionHeaderProps {
  title: string;
  description?: string;
  action?: ReactNode;
}

export function SectionHeader({ title, description, action }: SectionHeaderProps) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h2 className="text-[26px] font-normal leading-tight tracking-[-0.01em] text-[var(--ink)]">{title}</h2>
        {description && <p className="mt-2 max-w-2xl text-sm leading-6 text-[var(--body)]">{description}</p>}
      </div>
      {action}
    </div>
  );
}

interface EmptyPanelProps {
  title: string;
  description: string;
  action?: ReactNode;
}

export function EmptyPanel({ title, description, action }: EmptyPanelProps) {
  return (
    <div className="surface flex min-h-[260px] flex-col items-center justify-center p-10 text-center">
      <CircleDashed size={34} className="text-[var(--muted-soft)]" />
      <h3 className="mt-5 text-lg font-semibold text-[var(--ink)]">{title}</h3>
      <p className="mt-2 max-w-md text-sm leading-6 text-[var(--body)]">{description}</p>
      {action && <div className="mt-6">{action}</div>}
    </div>
  );
}

export function LiveRail({ items }: { items: Array<{ label: string; tone: 'thinking' | 'read' | 'edit' | 'grep' | 'done' }> }) {
  return (
    <div className="flex flex-wrap gap-2">
      {items.map((item) => (
        <span key={item.label} className={`timeline-pill ${item.tone}`}>
          {item.label}
        </span>
      ))}
    </div>
  );
}

export function RuntimePulse({ ok }: { ok: boolean }) {
  return (
    <span className="inline-flex items-center gap-2 text-sm text-[var(--body)]">
      {ok ? <Radio size={15} className="text-[var(--success)]" /> : <Activity size={15} className="text-[var(--error)]" />}
      {ok ? 'Daemon 已连接' : '等待 daemon'}
    </span>
  );
}
