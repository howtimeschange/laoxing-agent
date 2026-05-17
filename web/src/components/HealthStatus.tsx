import { useEffect, useState } from 'react';
import { healthCheck, type HealthResponse } from '@/api/client';

interface HealthStatusProps {
  compact?: boolean;
}

export function HealthStatus({ compact = false }: HealthStatusProps) {
  const [health, setHealth] = useState<HealthResponse>({ status: 'offline' });

  useEffect(() => {
    const check = async () => {
      const result = await healthCheck();
      setHealth(result);
    };
    check();
    const interval = window.setInterval(check, 30_000);
    return () => window.clearInterval(interval);
  }, []);

  const dotClass =
    health.status === 'ok'
      ? 'bg-[var(--success)]'
      : health.status === 'degraded'
        ? 'bg-[#c08532]'
        : 'bg-[var(--error)]';

  const label = health.status === 'ok' ? '在线' : health.status === 'degraded' ? '降级' : '离线';

  if (compact) {
    return (
      <span className="inline-flex items-center gap-2 text-xs text-[var(--body)]">
        <span className={`status-dot ${dotClass}`} />
        {label}
      </span>
    );
  }

  return (
    <div className="inline-flex items-center gap-2 rounded-full border border-[var(--hairline)] bg-[var(--surface)] px-3 py-1.5 text-xs text-[var(--body)]">
      <span className={`status-dot ${dotClass}`} />
      <span>{label}</span>
      {health.daemon_version && <span className="text-[var(--muted-soft)]">v{health.daemon_version}</span>}
    </div>
  );
}
