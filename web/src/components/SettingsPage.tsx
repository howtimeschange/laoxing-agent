import { useCallback, useEffect, useMemo, useState } from 'react';
import { PlugZap, RefreshCw, Save, ShieldCheck, TestTube2 } from 'lucide-react';
import {
  auditSummary,
  getConfig,
  heartbeatStatus,
  listModels,
  testModel,
  updateModel,
  type AuditSummaryResponse,
  type ConfigResponse,
  type HeartbeatStatusResponse,
  type ModelConfig,
  type ModelInfo,
  type ModelTestResult,
  type ModelUpdatePayload,
  type ProviderInfo,
} from '@/api/client';
import { EmptyPanel, SectionHeader, StatusBadge } from './dashboard/StatusPrimitives';

interface ModelFormState {
  default: string;
  provider: string;
  base_url: string;
  api_key_env: string;
  api_mode: string;
  context_length: string;
  reasoning: string;
  max_tokens: string;
  temperature: string;
  timeout: string;
  fallback_chain: string;
  api_key: string;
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
    context_length: String(model.context_length ?? 128000),
    reasoning: model.reasoning || 'medium',
    max_tokens: String(model.max_tokens ?? 8192),
    temperature: String(model.temperature ?? 0.7),
    timeout: String(model.timeout ?? 120),
    fallback_chain: JSON.stringify(model.fallback_chain || [], null, 2),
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
    context_length: Number(form.context_length),
    reasoning: form.reasoning,
    max_tokens: Number(form.max_tokens),
    temperature: Number(form.temperature),
    timeout: Number(form.timeout),
  };

  try {
    const parsed = JSON.parse(form.fallback_chain || '[]');
    if (Array.isArray(parsed)) {
      payload.fallback_chain = parsed;
    }
  } catch {
    payload.fallback_chain = [];
  }

  if (form.api_key.trim()) {
    payload.api_key = form.api_key.trim();
  }

  return payload;
}

export function SettingsPage() {
  const [config, setConfig] = useState<ConfigResponse | null>(null);
  const [providers, setProviders] = useState<Record<string, ProviderInfo>>({});
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [aliases, setAliases] = useState<Record<string, { provider: string; model: string }>>({});
  const [form, setForm] = useState<ModelFormState | null>(null);
  const [heartbeat, setHeartbeat] = useState<HeartbeatStatusResponse | null>(null);
  const [audit, setAudit] = useState<AuditSummaryResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isTesting, setIsTesting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<ModelTestResult | null>(null);

  const loadSettings = useCallback(async () => {
    setIsLoading(true);
    setMessage(null);
    try {
      const [configData, modelsData, heartbeatData, auditData] = await Promise.all([
        getConfig(),
        listModels(),
        heartbeatStatus(),
        auditSummary(7),
      ]);
      setConfig(configData);
      setProviders({ ...configData.providers, ...modelsData.providers });
      setModels(modelsData.models || []);
      setAliases(modelsData.aliases || {});
      setForm(formFromModel(configData.model));
      setHeartbeat(heartbeatData);
      setAudit(auditData);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : '加载设置失败');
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
  const canSubmit = Boolean(
    form?.default.trim() &&
      form.base_url.trim() &&
      form.provider &&
      Number.isFinite(Number(form.max_tokens)) &&
      Number.isFinite(Number(form.context_length)) &&
      Number.isFinite(Number(form.temperature)) &&
      Number.isFinite(Number(form.timeout)),
  );

  const updateField = (field: keyof ModelFormState, value: string) => {
    setForm((current) => (current ? { ...current, [field]: value } : current));
    setMessage(null);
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
                context_length: String(provider?.context_length || current.context_length),
              };
    });
    setMessage(null);
    setTestResult(null);
  };

  const handleTest = async () => {
    if (!form || !canSubmit) return;
    setIsTesting(true);
    setTestResult(null);
    setMessage(null);
    try {
      setTestResult(await testModel(payloadFromForm(form)));
    } catch (err) {
      setTestResult({
        ok: false,
        status: 'gateway_error',
        model: form.default,
        provider: form.provider,
        base_url: form.base_url,
        error: err instanceof Error ? err.message : '连接测试失败',
      });
    } finally {
      setIsTesting(false);
    }
  };

  const handleSave = async () => {
    if (!form || !canSubmit) return;
    setIsSaving(true);
    setMessage(null);
    try {
      const result = await updateModel(payloadFromForm(form));
      setConfig((current) => (current ? { ...current, model: result.model } : { model: result.model, providers }));
      setForm(formFromModel(result.model));
      setMessage('模型配置已保存。');
    } catch (err) {
      setMessage(err instanceof Error ? err.message : '保存模型配置失败');
    } finally {
      setIsSaving(false);
    }
  };

  if (isLoading) {
    return (
      <main className="min-h-0 flex-1 overflow-y-auto p-4 md:p-7">
        <SectionHeader title="设置" description="正在加载模型中枢和 daemon 健康状态。" />
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
          <section className="surface p-5">
            <div className="mb-6 flex items-center justify-between">
              <div>
                <div className="h-6 w-40 rounded-md bg-[var(--hairline)]" />
                <div className="mt-3 h-4 w-72 rounded-md bg-[var(--hairline-soft)]" />
              </div>
              <div className="h-8 w-24 rounded-full bg-[#f8e3e8]" />
            </div>
            <div className="grid gap-4 md:grid-cols-2">
              {Array.from({ length: 8 }).map((_, index) => (
                <div key={index}>
                  <div className="h-3 w-24 rounded bg-[var(--hairline)]" />
                  <div className="mt-2 h-11 rounded-lg border border-[var(--hairline)] bg-white" />
                </div>
              ))}
            </div>
          </section>
          <aside className="space-y-5">
            <div className="surface p-5">
              <div className="h-5 w-36 rounded bg-[var(--hairline)]" />
              <div className="mt-5 h-24 rounded-lg bg-[var(--canvas-soft)]" />
            </div>
            <div className="surface p-5">
              <div className="h-5 w-32 rounded bg-[var(--hairline)]" />
              <div className="mt-5 grid grid-cols-3 gap-2">
                <div className="h-16 rounded-lg bg-[#e6f2ea]" />
                <div className="h-16 rounded-lg bg-[#fbefd8]" />
                <div className="h-16 rounded-lg bg-[#f8e3e8]" />
              </div>
            </div>
          </aside>
        </div>
      </main>
    );
  }

  if (!form) {
    return (
      <main className="min-h-0 flex-1 overflow-y-auto p-4 md:p-7">
        <SectionHeader
          title="设置"
          description="Gateway 连接到 daemon 之前，模型配置暂不可用。"
          action={
            <button type="button" onClick={loadSettings} className="btn btn-secondary">
              <RefreshCw size={16} />
              重试
            </button>
          }
        />
        <EmptyPanel
          title="设置不可用"
          description={message || '启动 daemon 和 gateway 后，再重试加载模型中枢。'}
          action={
            <button type="button" onClick={loadSettings} className="btn btn-primary">
              重试
            </button>
          }
        />
      </main>
    );
  }

  return (
    <main className="min-h-0 flex-1 overflow-y-auto p-4 md:p-7">
      <SectionHeader
        title="设置"
        description="模型中枢让 provider 配置可见、可测试、可持久化。API Key 保存后不会再明文显示。"
        action={
          <button type="button" onClick={loadSettings} className="btn btn-secondary">
            <RefreshCw size={16} />
            重新加载
          </button>
        }
      />

      {message && (
        <div className="mb-5 rounded-lg border border-[var(--hairline)] bg-[var(--surface)] px-4 py-3 text-sm text-[var(--body)]">
          {message}
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
        <section className="surface p-5">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-4">
            <div>
              <h3 className="text-xl font-semibold">模型中枢</h3>
              <p className="mt-1 text-sm text-[var(--body)]">
                当前 provider：{activeProvider?.name || form.provider}
              </p>
            </div>
            <StatusBadge status={config?.model.api_key_set ? 'configured' : 'missing'} label={config?.model.api_key_set ? '密钥已配置' : '缺少密钥'} />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <label>
              <span className="label">Provider</span>
              <select value={form.provider} onChange={(event) => handleProviderChange(event.target.value)} className="input mt-2">
                {providerOptions.map((provider) => (
                  <option key={provider.id} value={provider.id}>
                    {provider.name}
                  </option>
                ))}
                {!providers[form.provider] && <option value={form.provider}>{form.provider}</option>}
              </select>
            </label>

            <label>
              <span className="label">模型</span>
              <input
                list="aegis-model-options"
                value={form.default}
                onChange={(event) => updateField('default', event.target.value)}
                className="input mt-2"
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

            {Object.keys(aliases).length > 0 && (
              <div className="md:col-span-2">
                <span className="label">内置别名</span>
                <div className="mt-2 flex flex-wrap gap-2">
                  {Object.entries(aliases).map(([alias, target]) => (
                    <button
                      key={alias}
                      type="button"
                      onClick={() => {
                        updateField('default', alias);
                        handleProviderChange(target.provider);
                      }}
                      className="rounded-lg border border-[var(--hairline)] bg-[var(--surface)] px-3 py-2 text-xs hover:border-[var(--primary)]"
                      title={`${target.provider} / ${target.model}`}
                    >
                      /{alias}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <label className="md:col-span-2">
              <span className="label">Base URL</span>
              <input value={form.base_url} onChange={(event) => updateField('base_url', event.target.value)} className="input mt-2" />
            </label>

            <label>
              <span className="label">API Key 环境变量</span>
              <input value={form.api_key_env} onChange={(event) => updateField('api_key_env', event.target.value)} className="input mt-2" />
            </label>

            <label>
              <span className="label">API 模式</span>
              <select value={form.api_mode} onChange={(event) => updateField('api_mode', event.target.value)} className="input mt-2">
                {API_MODES.map((mode) => (
                  <option key={mode.value} value={mode.value}>
                    {mode.label}
                  </option>
                ))}
                {!API_MODES.some((mode) => mode.value === form.api_mode) && <option value={form.api_mode}>{form.api_mode}</option>}
              </select>
            </label>

            <label>
              <span className="label">上下文长度</span>
              <input type="number" min="1" value={form.context_length} onChange={(event) => updateField('context_length', event.target.value)} className="input mt-2" />
            </label>

            <label>
              <span className="label">推理强度</span>
              <select value={form.reasoning} onChange={(event) => updateField('reasoning', event.target.value)} className="input mt-2">
                <option value="low">low</option>
                <option value="medium">medium</option>
                <option value="high">high</option>
                <option value="xhigh">xhigh</option>
              </select>
            </label>

            <label>
              <span className="label">最大 Token</span>
              <input type="number" min="1" value={form.max_tokens} onChange={(event) => updateField('max_tokens', event.target.value)} className="input mt-2" />
            </label>

            <label>
              <span className="label">温度</span>
              <input type="number" min="0" max="2" step="0.1" value={form.temperature} onChange={(event) => updateField('temperature', event.target.value)} className="input mt-2" />
            </label>

            <label>
              <span className="label">超时秒数</span>
              <input type="number" min="1" value={form.timeout} onChange={(event) => updateField('timeout', event.target.value)} className="input mt-2" />
            </label>

            <label>
              <span className="label">API Key</span>
              <input
                type="password"
                value={form.api_key}
                onChange={(event) => updateField('api_key', event.target.value)}
                className="input mt-2"
                placeholder={config?.model.api_key_set ? '已配置' : '粘贴后保存一次'}
              />
            </label>

            <label className="md:col-span-2">
              <span className="label">Fallback Chain JSON</span>
              <textarea
                value={form.fallback_chain}
                onChange={(event) => updateField('fallback_chain', event.target.value)}
                className="input mt-2 min-h-28 font-mono text-xs"
                spellCheck={false}
              />
            </label>
          </div>

          <div className="mt-5 flex flex-wrap gap-3">
            <button type="button" onClick={handleTest} disabled={!canSubmit || isTesting} className="btn btn-secondary">
              <TestTube2 size={16} />
              {isTesting ? '测试中...' : '测试连接'}
            </button>
            <button type="button" onClick={handleSave} disabled={!canSubmit || isSaving} className="btn btn-primary">
              <Save size={16} />
              {isSaving ? '保存中...' : '保存模型'}
            </button>
          </div>
        </section>

        <aside className="space-y-5">
          <div className="surface p-5">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-lg font-semibold">连接测试</h3>
              <PlugZap size={17} className="text-[var(--primary)]" />
            </div>
            {testResult ? (
              <div className="space-y-3 text-sm text-[var(--body)]">
                <StatusBadge status={testResult.ok ? 'ok' : 'missing'} label={testResult.status} />
                <div>模型：{testResult.model}</div>
                <div>Provider：{testResult.provider}</div>
                {typeof testResult.latency_ms === 'number' && <div>延迟：{testResult.latency_ms}ms</div>}
                {testResult.error && <div className="text-[var(--error)]">{testResult.error}</div>}
              </div>
            ) : (
              <p className="text-sm leading-6 text-[var(--body)]">保存模型变更前可以先跑一次连接测试。</p>
            )}
          </div>

          <div className="surface p-5">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-lg font-semibold">运行状态</h3>
              <ShieldCheck size={17} className="text-[var(--primary)]" />
            </div>
            <dl className="space-y-4 text-sm">
              <div>
                <dt className="label">心跳</dt>
                <dd className="mt-1 text-[var(--body)]">{heartbeat?.status || '未知'}</dd>
              </div>
              <div>
                <dt className="label">安全审计 / 7天</dt>
                <dd className="mt-2 grid grid-cols-3 gap-2">
                  <span className="rounded-lg bg-[#e6f2ea] p-2 text-center">{audit?.green || 0}</span>
                  <span className="rounded-lg bg-[#fbefd8] p-2 text-center">{audit?.yellow || 0}</span>
                  <span className="rounded-lg bg-[#f8e3e8] p-2 text-center">{audit?.red || 0}</span>
                </dd>
              </div>
              <div>
                <dt className="label">环境变量</dt>
                <dd className="mono mt-1 break-all text-xs text-[var(--body)]">{config?.model.api_key_env}</dd>
              </div>
            </dl>
          </div>
        </aside>
      </div>
    </main>
  );
}
