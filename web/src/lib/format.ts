export function toDate(timestamp?: number | null): Date | null {
  if (!timestamp) return null;
  return new Date(timestamp > 10_000_000_000 ? timestamp : timestamp * 1000);
}

export function formatRelativeTime(timestamp?: number | null): string {
  const date = toDate(timestamp);
  if (!date) return '从未';

  const diff = Date.now() - date.getTime();
  if (diff < 60_000) return '刚刚';
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)} 分钟前`;
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)} 小时前`;
  if (diff < 604_800_000) return `${Math.floor(diff / 86_400_000)} 天前`;
  return date.toLocaleDateString('zh-CN');
}

export function formatDateTime(timestamp?: number | null): string {
  const date = toDate(timestamp);
  if (!date) return '从未';
  return date.toLocaleString('zh-CN');
}

export function compactNumber(value?: number | null): string {
  if (typeof value !== 'number' || Number.isNaN(value)) return '0';
  return Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 1 }).format(value);
}

export function visibleAssistantContent(content: string): string {
  return content
    .replace(/<think>[\s\S]*?<\/think>/gi, '')
    .replace(/^<think>[\s\S]*$/i, '')
    .trimStart();
}

export function sessionTitle(title?: string | null): string {
  return title?.trim() || '未命名对话';
}
