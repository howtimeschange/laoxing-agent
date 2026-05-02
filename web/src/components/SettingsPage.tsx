import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  approvePairing,
  createPairing,
  getConfig,
  listChannels,
  listModels,
  listPairing,
  testChannel,
  testModel,
  updateChannel,
  updateModel,
  type ChannelConfig,
  type ChannelTestResult,
  type ConfigResponse,
  type ModelConfig,
  type ModelInfo,
  type ModelTestResult,
  type ModelUpdatePayload,
  type PairingApproved,
  type PairingPending,
  type ProviderInfo,
} from '@/api/client';

interface ModelFormState {
  default: string;
  provider: string;
  base_url: string;
  api_key_env: string;
  api_mode: string;
  max_tokens: string;
  temperature: string;
  timeout: string;
  api_key: string;
}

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

const API_MODES = [
  { value: 'chat_completions', label: 'OpenAI Chat Completions' },
  { value: 'anthropic_messages', label: 'Anthropic Messages' },
  { value: 'codex_responses', label: 'Codex Responses' },
];

function formFromModel(model: ModelConfig): ModelFormState {
  return {
    default: model.default || model.model || '',
    provider: model.provider || 'custom',
    base_url: model.base_url || '',
    api_key_env: model.api_key_env || '',
    api_mode: model.api_mode || 'chat_completions',
    max_tokens: String(model.max_tokens ?? 8192),
    temperature: String(model.temperature ?? 0.7),
    timeout: String(model.timeout ?? 120),
    api_key: '',
  };
}

function payloadFromForm(form: ModelFormState): ModelUpdatePayload {
  const payload: ModelUpdatePayload = {
    default: form.default.trim(),
    provider: form.provider,
    base_url: form.base_url.trim(),
    api_key_env: form.api_key_env.trim(),
    api_mode: form.api_mode,
    max_tokens: Number(form.max_tokens),
    temperature: Number(form.temperature),
    timeout: Number(form.timeout),
  };

  if (form.api_key.trim()) {
    payload.api_key = form.api_key.trim();
  }

  return payload;
}

function statusTone(ok?: boolean) {
  if (ok === true) return 'border-emerald-500/40 bg-emerald-500/10 text-emerald-200';
  if (ok === false) return 'border-red-500/40 bg-red-500/10 text-red-200';
  return 'border-[#2a2a2a] bg-[#151515] text-gray-300';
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

export function SettingsPage() {
  const [config, setConfig] = useState<ConfigResponse | null>(null);
  const [providers, setProviders] = useState<Record<string, ProviderInfo>>({});
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [channels, setChannels] = useState<ChannelConfig[]>([]);
  const [selectedChannelId, setSelectedChannelId] = useState<string | null>(null);
  const [channelForm, setChannelForm] = useState<ChannelFormState | null>(null);
  const [pendingPairing, setPendingPairing] = useState<PairingPending[]>([]);
  const [approvedPairing, setApprovedPairing] = useState<PairingApproved[]>([]);
  const [form, setForm] = useState<ModelFormState | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isTesting, setIsTesting] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<ModelTestResult | null>(null);
  const [channelTestResult, setChannelTestResult] = useState<ChannelTestResult | null>(null);
  const [channelMessage, setChannelMessage] = useState<string | null>(null);
  const [pairingMessage, setPairingMessage] = useState<string | null>(null);

  const loadSettings = useCallback(async () => {
    setIsLoading(true);
    setLoadError(null);
    try {
      const [configData, modelsData, channelsData] = await Promise.all([
        getConfig(),
        listModels(),
        listChannels(),
      ]);
      setConfig(configData);
      setProviders({ ...configData.providers, ...modelsData.providers });
      setModels(modelsData.models || []);
      setForm(formFromModel(configData.model));
      setChannels(channelsData.channels || []);
      setPendingPairing(channelsData.pairing?.pending || []);
      setApprovedPairing(channelsData.pairing?.approved || []);
      const preferred =
        channelsData.channels.find((channel) => channel.id !== 'web' && channel.id !== 'api') ||
        channelsData.channels[0];
      setSelectedChannelId((current) => current || preferred?.id || null);
      if (preferred) {
        setChannelForm(formFromChannel(preferred));
      }
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : 'Failed to load settings');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  const providerOptions = useMemo(
    () => Object.values(providers).sort((a, b) => a.name.localeCompare(b.name)),
    [providers],
  );

  const modelOptions = useMemo(() => {
    if (!form) return models;
    return models.filter((model) => !model.provider || model.provider === form.provider);
  }, [form, models]);

  const activeProvider = form ? providers[form.provider] : undefined;
  const selectedChannel = channels.find((channel) => channel.id === selectedChannelId) || null;
  const canSubmit = Boolean(
    form?.default.trim() &&
      form.base_url.trim() &&
      form.provider &&
      Number.isFinite(Number(form.max_tokens)) &&
      Number.isFinite(Number(form.temperature)) &&
      Number.isFinite(Number(form.timeout)),
  );
  const canSaveChannel = Boolean(channelForm && selectedChannelId);

  const updateField = (field: keyof ModelFormState, value: string) => {
    setForm((current) => (current ? { ...current, [field]: value } : current));
    setSaveMessage(null);
    setTestResult(null);
  };

  const handleProviderChange = (providerId: string) => {
    const provider = providers[providerId];
    setForm((current) => {
      if (!current) return current;
      return {
        ...current,
        provider: providerId,
        base_url: provider?.base_url || current.base_url,
        api_key_env: provider?.api_key_env || current.api_key_env,
        api_mode: provider?.api_mode || current.api_mode,
      };
    });
    setSaveMessage(null);
    setTestResult(null);
  };

  const handleTest = async () => {
    if (!form || !canSubmit) return;
    setIsTesting(true);
    setTestResult(null);
    setSaveMessage(null);
    try {
      setTestResult(await testModel(payloadFromForm(form)));
    } catch (err) {
      setTestResult({
        ok: false,
        status: 'gateway_error',
        model: form.default,
        provider: form.provider,
        base_url: form.base_url,
        error: err instanceof Error ? err.message : 'Connection test failed',
      });
    } finally {
      setIsTesting(false);
    }
  };

  const handleSave = async () => {
    if (!form || !canSubmit) return;
    setIsSaving(true);
    setSaveMessage(null);
    try {
      const result = await updateModel(payloadFromForm(form));
      setConfig((current) =>
        current ? { ...current, model: result.model } : { model: result.model, providers },
      );
      setForm(formFromModel(result.model));
      setSaveMessage('Model configuration saved.');
    } catch (err) {
      setSaveMessage(err instanceof Error ? err.message : 'Failed to save model configuration');
    } finally {
      setIsSaving(false);
    }
  };

  const handleSelectChannel = (channelId: string) => {
    const channel = channels.find((item) => item.id === channelId);
    setSelectedChannelId(channelId);
    setChannelForm(channel ? formFromChannel(channel) : null);
    setChannelTestResult(null);
    setChannelMessage(null);
    setPairingMessage(null);
  };

  const updateChannelField = <K extends keyof ChannelFormState>(field: K, value: ChannelFormState[K]) => {
    setChannelForm((current) => (current ? { ...current, [field]: value } : current));
    setChannelMessage(null);
    setPairingMessage(null);
    setChannelTestResult(null);
  };

  const reloadPairing = async (channelId: string) => {
    const result = await listPairing(channelId);
    setPendingPairing((current) => [
      ...current.filter((item) => item.platform !== channelId),
      ...result.pending,
    ]);
    setApprovedPairing((current) => [
      ...current.filter((item) => item.platform !== channelId),
      ...result.approved,
    ]);
  };

  const handleSaveChannel = async () => {
    if (!selectedChannelId || !channelForm || !canSaveChannel) return;
    setChannelMessage(null);
    try {
      const result = await updateChannel(selectedChannelId, {
        enabled: channelForm.enabled,
        token_env: channelForm.token_env.trim(),
        home_channel: channelForm.home_channel.trim(),
        home_channel_name: channelForm.home_channel_name.trim(),
        pairing_enabled: channelForm.pairing_enabled,
        policy: channelForm.policy,
        settings: { require_mention: channelForm.require_mention },
      });
      setChannels((current) =>
        current.map((channel) => (channel.id === selectedChannelId ? result.channel : channel)),
      );
      setChannelForm(formFromChannel(result.channel));
      setChannelMessage('Channel configuration saved.');
    } catch (err) {
      setChannelMessage(err instanceof Error ? err.message : 'Failed to save channel');
    }
  };

  const handleTestChannel = async () => {
    if (!selectedChannelId) return;
    setChannelTestResult(null);
    setChannelMessage(null);
    try {
      setChannelTestResult(await testChannel(selectedChannelId));
    } catch (err) {
      setChannelTestResult({
        ok: false,
        status: err instanceof Error ? err.message : 'Channel test failed',
        channel: selectedChannelId,
      });
    }
  };

  const handleCreatePairing = async () => {
    if (!selectedChannelId || !channelForm?.pairing_user_id.trim()) return;
    setPairingMessage(null);
    try {
      const created = await createPairing(selectedChannelId, {
        user_id: channelForm.pairing_user_id.trim(),
        user_name: channelForm.pairing_user_name.trim() || undefined,
      });
      setPendingPairing((current) => [
        ...current.filter(
          (item) => !(item.platform === created.platform && item.user_id === created.user_id),
        ),
        created,
      ]);
      setPairingMessage(`Pairing code: ${created.code}`);
    } catch (err) {
      setPairingMessage(err instanceof Error ? err.message : 'Failed to create pairing code');
    }
  };

  const handleApprovePairing = async (code?: string) => {
    if (!selectedChannelId || !channelForm) return;
    const approvalCode = (code || channelForm.approve_code).trim();
    if (!approvalCode) return;
    setPairingMessage(null);
    try {
      const result = await approvePairing({ platform: selectedChannelId, code: approvalCode });
      setPendingPairing((current) =>
        current.filter((item) => !(item.platform === selectedChannelId && item.code === approvalCode)),
      );
      setApprovedPairing((current) => [
        ...current.filter(
          (item) => !(item.platform === result.approved.platform && item.user_id === result.approved.user_id),
        ),
        result.approved,
      ]);
      setChannelForm((current) => (current ? { ...current, approve_code: '' } : current));
      setPairingMessage('Pairing approved.');
      await reloadPairing(selectedChannelId);
    } catch (err) {
      setPairingMessage(err instanceof Error ? err.message : 'Failed to approve pairing');
    }
  };

  if (isLoading) {
    return (
      <main className="flex-1 overflow-y-auto bg-[#0f0f0f] p-6">
        <div className="text-sm text-gray-500">Loading settings...</div>
      </main>
    );
  }

  if (loadError || !form) {
    return (
      <main className="flex-1 overflow-y-auto bg-[#0f0f0f] p-6">
        <div className="max-w-3xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-200">
          {loadError || 'Settings are unavailable.'}
        </div>
        <button
          type="button"
          onClick={loadSettings}
          className="mt-4 rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500"
        >
          Retry
        </button>
      </main>
    );
  }

  return (
    <main className="flex-1 overflow-y-auto bg-[#0f0f0f] p-6">
      <div className="max-w-5xl">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold text-gray-100">Model Settings</h2>
            <p className="mt-1 text-sm text-gray-500">
              Default model, provider endpoint, and connection test.
            </p>
          </div>
          <div className="text-right text-xs text-gray-500">
            <div>Active provider</div>
            <div className="mt-1 font-medium text-gray-300">{activeProvider?.name || form.provider}</div>
          </div>
        </div>

        <section className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_280px]">
          <div className="border border-[#2a2a2a] bg-[#171717] p-5">
            <div className="grid gap-4 md:grid-cols-2">
              <label className="block">
                <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Provider</span>
                <select
                  value={form.provider}
                  onChange={(event) => handleProviderChange(event.target.value)}
                  className="mt-2 w-full rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100"
                >
                  {providerOptions.map((provider) => (
                    <option key={provider.id} value={provider.id}>
                      {provider.name}
                    </option>
                  ))}
                  {!providers[form.provider] && <option value={form.provider}>{form.provider}</option>}
                </select>
              </label>

              <label className="block">
                <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Model</span>
                <input
                  list="aegis-model-options"
                  value={form.default}
                  onChange={(event) => updateField('default', event.target.value)}
                  className="mt-2 w-full rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100 placeholder-gray-600"
                  placeholder="provider/model-id"
                />
                <datalist id="aegis-model-options">
                  {modelOptions.map((model) => (
                    <option key={`${model.provider || 'any'}:${model.id}`} value={model.id}>
                      {model.name}
                    </option>
                  ))}
                </datalist>
              </label>

              <label className="block md:col-span-2">
                <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Base URL</span>
                <input
                  value={form.base_url}
                  onChange={(event) => updateField('base_url', event.target.value)}
                  className="mt-2 w-full rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100 placeholder-gray-600"
                  placeholder="https://api.example.com/v1"
                />
              </label>

              <label className="block">
                <span className="text-xs font-medium uppercase tracking-wide text-gray-500">API Key Env</span>
                <input
                  value={form.api_key_env}
                  onChange={(event) => updateField('api_key_env', event.target.value)}
                  className="mt-2 w-full rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100 placeholder-gray-600"
                  placeholder="OPENROUTER_API_KEY"
                />
              </label>

              <label className="block">
                <span className="text-xs font-medium uppercase tracking-wide text-gray-500">API Mode</span>
                <select
                  value={form.api_mode}
                  onChange={(event) => updateField('api_mode', event.target.value)}
                  className="mt-2 w-full rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100"
                >
                  {API_MODES.map((mode) => (
                    <option key={mode.value} value={mode.value}>
                      {mode.label}
                    </option>
                  ))}
                  {!API_MODES.some((mode) => mode.value === form.api_mode) && (
                    <option value={form.api_mode}>{form.api_mode}</option>
                  )}
                </select>
              </label>

              <label className="block">
                <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Max Tokens</span>
                <input
                  type="number"
                  min="1"
                  value={form.max_tokens}
                  onChange={(event) => updateField('max_tokens', event.target.value)}
                  className="mt-2 w-full rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100"
                />
              </label>

              <label className="block">
                <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Temperature</span>
                <input
                  type="number"
                  min="0"
                  max="2"
                  step="0.1"
                  value={form.temperature}
                  onChange={(event) => updateField('temperature', event.target.value)}
                  className="mt-2 w-full rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100"
                />
              </label>

              <label className="block">
                <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Timeout Seconds</span>
                <input
                  type="number"
                  min="1"
                  value={form.timeout}
                  onChange={(event) => updateField('timeout', event.target.value)}
                  className="mt-2 w-full rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100"
                />
              </label>

              <label className="block">
                <span className="text-xs font-medium uppercase tracking-wide text-gray-500">API Key</span>
                <input
                  type="password"
                  value={form.api_key}
                  onChange={(event) => updateField('api_key', event.target.value)}
                  className="mt-2 w-full rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100 placeholder-gray-600"
                  placeholder={config?.model.api_key_set ? 'Configured' : 'Optional one-time save'}
                />
              </label>
            </div>

            <div className="mt-5 flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={handleTest}
                disabled={!canSubmit || isTesting}
                className="rounded-md border border-[#3a3a3a] px-4 py-2 text-sm font-medium text-gray-100 hover:border-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {isTesting ? 'Testing...' : 'Test Connection'}
              </button>
              <button
                type="button"
                onClick={handleSave}
                disabled={!canSubmit || isSaving}
                className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {isSaving ? 'Saving...' : 'Save Configuration'}
              </button>
              {saveMessage && <span className="text-sm text-gray-400">{saveMessage}</span>}
            </div>
          </div>

          <aside className="space-y-4">
            <div className="border border-[#2a2a2a] bg-[#171717] p-4">
              <h3 className="text-sm font-medium text-gray-200">Current</h3>
              <dl className="mt-4 space-y-3 text-sm">
                <div>
                  <dt className="text-xs uppercase tracking-wide text-gray-500">Model</dt>
                  <dd className="mt-1 break-words text-gray-200">{config?.model.default}</dd>
                </div>
                <div>
                  <dt className="text-xs uppercase tracking-wide text-gray-500">Key Status</dt>
                  <dd className={config?.model.api_key_set ? 'mt-1 text-emerald-300' : 'mt-1 text-amber-300'}>
                    {config?.model.api_key_set ? 'Configured' : 'Missing'}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs uppercase tracking-wide text-gray-500">Env Var</dt>
                  <dd className="mt-1 break-words text-gray-300">{config?.model.api_key_env}</dd>
                </div>
              </dl>
            </div>

            <div className={`border p-4 text-sm ${statusTone(testResult?.ok)}`}>
              <h3 className="font-medium">Connection Test</h3>
              {testResult ? (
                <div className="mt-3 space-y-2">
                  <div>Status: {testResult.status}</div>
                  {typeof testResult.latency_ms === 'number' && <div>Latency: {testResult.latency_ms}ms</div>}
                  {testResult.error && <div className="break-words text-red-200">{testResult.error}</div>}
                </div>
              ) : (
                <p className="mt-3 text-gray-500">No test run yet.</p>
              )}
            </div>
          </aside>
        </section>

        <section className="mt-6 border border-[#2a2a2a] bg-[#171717] p-5">
          <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
            <div>
              <h3 className="text-base font-semibold text-gray-100">Channel Settings</h3>
              <p className="mt-1 text-sm text-gray-500">
                Platform config, known targets, and pairing approvals.
              </p>
            </div>
            <select
              value={selectedChannelId || ''}
              onChange={(event) => handleSelectChannel(event.target.value)}
              className="w-full rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100 sm:w-64"
            >
              {channels.map((channel) => (
                <option key={channel.id} value={channel.id}>
                  {channel.name || channel.id}
                </option>
              ))}
            </select>
          </div>

          {selectedChannel && channelForm ? (
            <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
              <div className="grid gap-4 md:grid-cols-2">
                <label className="flex items-center gap-3 rounded-md border border-[#2a2a2a] bg-[#101010] px-3 py-2">
                  <input
                    type="checkbox"
                    checked={channelForm.enabled}
                    onChange={(event) => updateChannelField('enabled', event.target.checked)}
                    className="h-4 w-4"
                  />
                  <span className="text-sm text-gray-200">Enabled</span>
                </label>

                <label className="flex items-center gap-3 rounded-md border border-[#2a2a2a] bg-[#101010] px-3 py-2">
                  <input
                    type="checkbox"
                    checked={channelForm.pairing_enabled}
                    onChange={(event) => updateChannelField('pairing_enabled', event.target.checked)}
                    className="h-4 w-4"
                    disabled={!selectedChannel.supports_pairing}
                  />
                  <span className="text-sm text-gray-200">Pairing</span>
                </label>

                <label className="block">
                  <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Token Env</span>
                  <input
                    value={channelForm.token_env}
                    onChange={(event) => updateChannelField('token_env', event.target.value)}
                    className="mt-2 w-full rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100 placeholder-gray-600"
                    placeholder={selectedChannel.token_env}
                  />
                </label>

                <label className="block">
                  <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Policy</span>
                  <select
                    value={channelForm.policy}
                    onChange={(event) => updateChannelField('policy', event.target.value)}
                    className="mt-2 w-full rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100"
                  >
                    {selectedChannel.policies.map((policy) => (
                      <option key={policy} value={policy}>
                        {policy}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block">
                  <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Home Channel</span>
                  <input
                    value={channelForm.home_channel}
                    onChange={(event) => updateChannelField('home_channel', event.target.value)}
                    className="mt-2 w-full rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100 placeholder-gray-600"
                    placeholder={selectedChannel.home_env || 'channel id'}
                  />
                </label>

                <label className="block">
                  <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Home Label</span>
                  <input
                    value={channelForm.home_channel_name}
                    onChange={(event) => updateChannelField('home_channel_name', event.target.value)}
                    className="mt-2 w-full rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100 placeholder-gray-600"
                    placeholder="Old Xing DM"
                  />
                </label>

                <label className="flex items-center gap-3 rounded-md border border-[#2a2a2a] bg-[#101010] px-3 py-2 md:col-span-2">
                  <input
                    type="checkbox"
                    checked={channelForm.require_mention}
                    onChange={(event) => updateChannelField('require_mention', event.target.checked)}
                    className="h-4 w-4"
                  />
                  <span className="text-sm text-gray-200">Require mention in group channels</span>
                </label>

                <div className="flex flex-wrap items-center gap-3 md:col-span-2">
                  <button
                    type="button"
                    onClick={handleTestChannel}
                    className="rounded-md border border-[#3a3a3a] px-4 py-2 text-sm font-medium text-gray-100 hover:border-blue-500"
                  >
                    Test Channel
                  </button>
                  <button
                    type="button"
                    onClick={handleSaveChannel}
                    disabled={!canSaveChannel}
                    className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    Save Channel
                  </button>
                  {channelMessage && <span className="text-sm text-gray-400">{channelMessage}</span>}
                </div>

                {channelTestResult && (
                  <div className={`border p-3 text-sm md:col-span-2 ${statusTone(channelTestResult.ok)}`}>
                    {channelTestResult.channel}: {channelTestResult.status}
                  </div>
                )}
              </div>

              <aside className="space-y-4">
                <div className="border border-[#2a2a2a] bg-[#101010] p-4">
                  <h4 className="text-sm font-medium text-gray-200">Directory</h4>
                  <div className="mt-3 space-y-2">
                    {selectedChannel.directory.length ? (
                      selectedChannel.directory.slice(0, 6).map((entry) => (
                        <div key={entry.id} className="flex items-center justify-between gap-3 text-sm">
                          <span className="min-w-0 truncate text-gray-300">{entry.name}</span>
                          <span className="shrink-0 text-xs text-gray-500">{entry.id}</span>
                        </div>
                      ))
                    ) : (
                      <div className="text-sm text-gray-500">No known targets yet.</div>
                    )}
                  </div>
                </div>

                <div className="border border-[#2a2a2a] bg-[#101010] p-4">
                  <h4 className="text-sm font-medium text-gray-200">Pairing</h4>
                  <div className="mt-3 grid gap-2">
                    <input
                      value={channelForm.pairing_user_id}
                      onChange={(event) => updateChannelField('pairing_user_id', event.target.value)}
                      className="rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100 placeholder-gray-600"
                      placeholder="User ID"
                    />
                    <input
                      value={channelForm.pairing_user_name}
                      onChange={(event) => updateChannelField('pairing_user_name', event.target.value)}
                      className="rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100 placeholder-gray-600"
                      placeholder="Display name"
                    />
                    <button
                      type="button"
                      onClick={handleCreatePairing}
                      disabled={!channelForm.pairing_user_id.trim()}
                      className="rounded-md border border-[#3a3a3a] px-3 py-2 text-sm font-medium text-gray-100 hover:border-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      Create Code
                    </button>
                  </div>

                  <div className="mt-4 grid gap-2">
                    <input
                      value={channelForm.approve_code}
                      onChange={(event) => updateChannelField('approve_code', event.target.value)}
                      className="rounded-md border border-[#333] bg-[#0f0f0f] px-3 py-2 text-sm text-gray-100 placeholder-gray-600"
                      placeholder="Approval code"
                    />
                    <button
                      type="button"
                      onClick={() => handleApprovePairing()}
                      disabled={!channelForm.approve_code.trim()}
                      className="rounded-md bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      Approve Code
                    </button>
                  </div>

                  {pairingMessage && <div className="mt-3 break-words text-sm text-gray-300">{pairingMessage}</div>}
                </div>

                <div className="border border-[#2a2a2a] bg-[#101010] p-4">
                  <h4 className="text-sm font-medium text-gray-200">Pending</h4>
                  <div className="mt-3 space-y-2">
                    {pendingPairing.filter((item) => item.platform === selectedChannel.id).length ? (
                      pendingPairing
                        .filter((item) => item.platform === selectedChannel.id)
                        .map((item) => (
                          <button
                            key={`${item.platform}:${item.code}`}
                            type="button"
                            onClick={() => handleApprovePairing(item.code)}
                            className="flex w-full items-center justify-between gap-3 rounded-md border border-[#2a2a2a] px-3 py-2 text-left text-sm text-gray-300 hover:border-blue-500"
                          >
                            <span className="min-w-0 truncate">{item.user_name || item.user_id}</span>
                            <span className="shrink-0 font-mono text-xs text-blue-300">{item.code}</span>
                          </button>
                        ))
                    ) : (
                      <div className="text-sm text-gray-500">No pending codes.</div>
                    )}
                  </div>
                  <div className="mt-4 text-xs text-gray-500">
                    Approved: {approvedPairing.filter((item) => item.platform === selectedChannel.id).length}
                  </div>
                </div>
              </aside>
            </div>
          ) : (
            <div className="text-sm text-gray-500">No channels available.</div>
          )}
        </section>
      </div>
    </main>
  );
}
