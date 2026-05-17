import { useEffect, useMemo, useState } from 'react';
import { Cable, Check, KeyRound, Link2, RefreshCw, Save, TestTube2 } from 'lucide-react';
import {
  approvePairing,
  createPairing,
  listChannels,
  testChannel,
  updateChannel,
  type ChannelConfig,
  type ChannelTestResult,
  type PairingApproved,
  type PairingPending,
} from '@/api/client';
import { EmptyPanel, SectionHeader, StatusBadge } from './dashboard/StatusPrimitives';

interface ChannelFormState {
  enabled: boolean;
  token_env: string;
  home_channel: string;
  home_channel_name: string;
  pairing_enabled: boolean;
  policy: string;
  require_mention: boolean;
  pairing_user_id: string;
  pairing_user_name: string;
  approve_code: string;
}

function formFromChannel(channel: ChannelConfig): ChannelFormState {
  return {
    enabled: channel.enabled,
    token_env: channel.token_env || '',
    home_channel: channel.home_channel || '',
    home_channel_name: channel.directory?.find((entry) => entry.id === channel.home_channel)?.name || '',
    pairing_enabled: channel.pairing_enabled,
    policy: channel.policy || 'disabled',
    require_mention: Boolean(channel.settings?.require_mention),
    pairing_user_id: '',
    pairing_user_name: '',
    approve_code: '',
  };
}

export function ChannelsPage() {
  const [channels, setChannels] = useState<ChannelConfig[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [form, setForm] = useState<ChannelFormState | null>(null);
  const [pending, setPending] = useState<PairingPending[]>([]);
  const [approved, setApproved] = useState<PairingApproved[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [message, setMessage] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<ChannelTestResult | null>(null);

  const selected = useMemo(() => channels.find((channel) => channel.id === selectedId) || null, [channels, selectedId]);
  const platformPending = pending.filter((item) => !selectedId || item.platform === selectedId);
  const platformApproved = approved.filter((item) => !selectedId || item.platform === selectedId);

  const load = async () => {
    setIsLoading(true);
    setMessage(null);
    try {
      const data = await listChannels();
      const nextChannels = data.channels || [];
      setChannels(nextChannels);
      setPending(data.pairing?.pending || []);
      setApproved(data.pairing?.approved || []);
      const nextSelected =
        nextChannels.find((channel) => channel.id === selectedId) ||
        nextChannels.find((channel) => channel.id !== 'web' && channel.id !== 'api') ||
        nextChannels[0] ||
        null;
      setSelectedId(nextSelected?.id || null);
      setForm(nextSelected ? formFromChannel(nextSelected) : null);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : '加载渠道失败');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const selectChannel = (channelId: string) => {
    const next = channels.find((channel) => channel.id === channelId) || null;
    setSelectedId(channelId);
    setForm(next ? formFromChannel(next) : null);
    setMessage(null);
    setTestResult(null);
  };

  const updateField = <K extends keyof ChannelFormState>(field: K, value: ChannelFormState[K]) => {
    setForm((current) => (current ? { ...current, [field]: value } : current));
    setMessage(null);
    setTestResult(null);
  };

  const save = async () => {
    if (!selected || !form) return;
    setMessage(null);
    const result = await updateChannel(selected.id, {
      enabled: form.enabled,
      token_env: form.token_env.trim(),
      home_channel: form.home_channel.trim(),
      home_channel_name: form.home_channel_name.trim(),
      pairing_enabled: form.pairing_enabled,
      policy: form.policy,
      settings: { require_mention: form.require_mention },
    });
    setChannels((current) => current.map((channel) => (channel.id === selected.id ? result.channel : channel)));
    setForm(formFromChannel(result.channel));
    setMessage('渠道已保存。');
  };

  const runTest = async () => {
    if (!selected) return;
    setMessage(null);
    try {
      setTestResult(await testChannel(selected.id));
    } catch (err) {
      setTestResult({
        ok: false,
        status: err instanceof Error ? err.message : '渠道测试失败',
        channel: selected.id,
      });
    }
  };

  const createCode = async () => {
    if (!selected || !form?.pairing_user_id.trim()) return;
    const created = await createPairing(selected.id, {
      user_id: form.pairing_user_id.trim(),
      user_name: form.pairing_user_name.trim() || undefined,
    });
    setPending((current) => [
      ...current.filter((item) => !(item.platform === created.platform && item.user_id === created.user_id)),
      created,
    ]);
    setMessage(`配对码：${created.code}`);
  };

  const approveCode = async (code?: string) => {
    if (!selected || !form) return;
    const approvalCode = (code || form.approve_code).trim();
    if (!approvalCode) return;
    const result = await approvePairing({ platform: selected.id, code: approvalCode });
    setPending((current) => current.filter((item) => !(item.platform === selected.id && item.code === approvalCode)));
    setApproved((current) => [
      ...current.filter((item) => !(item.platform === result.approved.platform && item.user_id === result.approved.user_id)),
      result.approved,
    ]);
    updateField('approve_code', '');
    setMessage('配对已批准。');
  };

  return (
    <main className="min-h-0 flex-1 overflow-y-auto p-4 md:p-7">
      <SectionHeader
        title="渠道"
        description="配置聊天入口、默认目标、目录记录和用户配对。计划中的适配器会明确标出，方便区分配置和真实传输。"
        action={
          <button type="button" onClick={load} className="btn btn-secondary">
            <RefreshCw size={16} />
            刷新
          </button>
        }
      />

      {message && (
        <div className="mb-5 rounded-lg border border-[var(--hairline)] bg-[var(--surface)] px-4 py-3 text-sm text-[var(--body)]">
          {message}
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-[320px_minmax(0,1fr)]">
        <aside className="surface p-3">
          {isLoading ? (
            <EmptyPanel title="正在加载渠道" description="从 daemon 读取渠道注册表。" />
          ) : (
            <div className="space-y-2">
              {channels.map((channel) => (
                <button
                  key={channel.id}
                  type="button"
                  onClick={() => selectChannel(channel.id)}
                  className={`w-full rounded-lg border p-4 text-left transition-colors ${
                    selectedId === channel.id
                      ? 'border-[var(--primary)] bg-[#fff2ec]'
                      : 'border-[var(--hairline)] bg-white hover:border-[var(--primary)]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <Cable size={16} className="text-[var(--primary)]" />
                      <span className="font-semibold">{channel.name || channel.id}</span>
                    </div>
                    <StatusBadge status={channel.configured ? 'configured' : channel.adapter === 'planned' ? 'planned' : 'missing'} />
                  </div>
                  <div className="mt-2 text-xs text-[var(--muted)]">{channel.adapter} 适配器</div>
                </button>
              ))}
            </div>
          )}
        </aside>

        {selected && form ? (
          <section className="grid gap-5 2xl:grid-cols-[minmax(0,1fr)_360px]">
            <div className="surface p-5">
              <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="text-xl font-semibold">{selected.name || selected.id}</h3>
                  <p className="mt-1 text-sm text-[var(--body)]">
                    Token 环境变量 <span className="mono">{selected.token_env || form.token_env}</span>
                  </p>
                </div>
                <StatusBadge status={selected.adapter === 'planned' ? 'planned' : selected.configured ? 'configured' : 'missing'} />
              </div>

              <div className="grid gap-4 md:grid-cols-2">
                <label className="flex items-center gap-3 rounded-lg border border-[var(--hairline)] bg-[var(--canvas-soft)] px-4 py-3">
                  <input
                    type="checkbox"
                    checked={form.enabled}
                    onChange={(event) => updateField('enabled', event.target.checked)}
                  />
                  <span className="text-sm font-medium">启用</span>
                </label>
                <label className="flex items-center gap-3 rounded-lg border border-[var(--hairline)] bg-[var(--canvas-soft)] px-4 py-3">
                  <input
                    type="checkbox"
                    checked={form.pairing_enabled}
                    disabled={!selected.supports_pairing}
                    onChange={(event) => updateField('pairing_enabled', event.target.checked)}
                  />
                  <span className="text-sm font-medium">启用配对</span>
                </label>
                <label>
                  <span className="label">Token 环境变量</span>
                  <input
                    value={form.token_env}
                    onChange={(event) => updateField('token_env', event.target.value)}
                    className="input mt-2"
                  />
                </label>
                <label>
                  <span className="label">策略</span>
                  <select value={form.policy} onChange={(event) => updateField('policy', event.target.value)} className="input mt-2">
                    {selected.policies.map((policy) => (
                      <option key={policy} value={policy}>
                        {policy}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  <span className="label">默认渠道</span>
                  <input
                    value={form.home_channel}
                    onChange={(event) => updateField('home_channel', event.target.value)}
                    className="input mt-2"
                    placeholder="房间 / 聊天 / 用户 ID"
                  />
                </label>
                <label>
                  <span className="label">默认渠道名称</span>
                  <input
                    value={form.home_channel_name}
                    onChange={(event) => updateField('home_channel_name', event.target.value)}
                    className="input mt-2"
                    placeholder="显示名称"
                  />
                </label>
                <label className="flex items-center gap-3 rounded-lg border border-[var(--hairline)] bg-[var(--canvas-soft)] px-4 py-3 md:col-span-2">
                  <input
                    type="checkbox"
                    checked={form.require_mention}
                    onChange={(event) => updateField('require_mention', event.target.checked)}
                  />
                  <span className="text-sm font-medium">需要 @ 后才响应</span>
                </label>
              </div>

              <div className="mt-5 flex flex-wrap gap-3">
                <button type="button" onClick={save} className="btn btn-primary">
                  <Save size={16} />
                  保存
                </button>
                <button type="button" onClick={runTest} className="btn btn-secondary">
                  <TestTube2 size={16} />
                  测试
                </button>
              </div>
            </div>

            <aside className="space-y-5">
              <div className="surface p-5">
                <div className="mb-4 flex items-center justify-between">
                  <h3 className="text-lg font-semibold">测试结果</h3>
                  <KeyRound size={16} className="text-[var(--primary)]" />
                </div>
                {testResult ? (
                  <div className="space-y-3 text-sm text-[var(--body)]">
                    <StatusBadge status={testResult.ok ? 'ok' : 'missing'} label={testResult.status} />
                    <div>渠道：{testResult.channel}</div>
                    <div>默认目标：{testResult.home_channel || '未设置'}</div>
                  </div>
                ) : (
                  <p className="text-sm leading-6 text-[var(--body)]">运行测试来验证当前可见配置。</p>
                )}
              </div>

              <div className="surface p-5">
                <div className="mb-4 flex items-center justify-between">
                  <h3 className="text-lg font-semibold">配对</h3>
                  <Link2 size={16} className="text-[var(--primary)]" />
                </div>
                <div className="space-y-3">
                  <input
                    value={form.pairing_user_id}
                    onChange={(event) => updateField('pairing_user_id', event.target.value)}
                    className="input"
                    placeholder="用户 ID"
                  />
                  <input
                    value={form.pairing_user_name}
                    onChange={(event) => updateField('pairing_user_name', event.target.value)}
                    className="input"
                    placeholder="用户名称"
                  />
                  <button type="button" onClick={createCode} className="btn btn-secondary w-full">
                    创建配对码
                  </button>
                  <div className="flex gap-2">
                    <input
                      value={form.approve_code}
                      onChange={(event) => updateField('approve_code', event.target.value)}
                      className="input"
                      placeholder="批准配对码"
                    />
                    <button type="button" onClick={() => approveCode()} className="btn btn-primary px-3" aria-label="批准配对码">
                      <Check size={16} />
                    </button>
                  </div>
                </div>

                <div className="mt-5 space-y-3">
                  <div className="label">待批准</div>
                  {platformPending.length === 0 ? (
                    <p className="text-sm text-[var(--muted)]">没有待批准用户。</p>
                  ) : (
                    platformPending.map((item) => (
                      <button
                        key={`${item.platform}:${item.code}`}
                        type="button"
                        onClick={() => approveCode(item.code)}
                        className="w-full rounded-lg border border-[var(--hairline)] bg-[var(--canvas-soft)] p-3 text-left text-sm"
                      >
                        <div className="font-semibold">{item.user_name || item.user_id}</div>
                        <div className="mono mt-1 text-xs text-[var(--primary)]">{item.code}</div>
                      </button>
                    ))
                  )}
                  <div className="label pt-2">已批准</div>
                  {platformApproved.length === 0 ? (
                    <p className="text-sm text-[var(--muted)]">没有已批准用户。</p>
                  ) : (
                    platformApproved.map((item) => (
                      <div key={`${item.platform}:${item.user_id}`} className="rounded-lg bg-[#e6f2ea] p-3 text-sm">
                        {item.user_name || item.user_id}
                      </div>
                    ))
                  )}
                </div>
              </div>
            </aside>
          </section>
        ) : (
          <EmptyPanel title="未选择渠道" description="从注册表里选择一个渠道进行编辑。" />
        )}
      </div>
    </main>
  );
}
