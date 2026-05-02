import { useEffect, useState } from 'react';
import { healthCheck, type HealthResponse } from '@/api/client';

export function HealthStatus() {
  const [health, setHealth] = useState<HealthResponse>({ status: 'offline' });

  useEffect(() => {
    const check = async () => {
      const result = await healthCheck();
      setHealth(result);
    };
    check();
    const interval = setInterval(check, 30000);
    return () => clearInterval(interval);
  }, []);

  const statusColors = {
    ok: 'bg-green-500',
    degraded: 'bg-yellow-500',
    offline: 'bg-red-500',
  };

  const statusText = {
    ok: 'Online',
    degraded: 'Degraded',
    offline: 'Offline',
  };

  return (
    <div className="flex items-center gap-2 text-xs">
      <span className={`w-2 h-2 rounded-full ${statusColors[health.status]}`} />
      <span className="text-gray-400">{statusText[health.status]}</span>
      {health.daemon_version && (
        <span className="text-gray-500">v{health.daemon_version}</span>
      )}
    </div>
  );
}
