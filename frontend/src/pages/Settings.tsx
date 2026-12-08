import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bell,
  Cloud,
  DatabaseBackup,
  FolderOpen,
  KeyRound,
  Network,
  Save,
  Settings2,
  ShieldCheck,
} from 'lucide-react';
import { api } from '../api';
import {
  Callout,
  Card,
  CardHeader,
  ErrorState,
  Field,
  Loading,
  PageHeader,
  Pill,
  useUi,
} from '../components/ui';
import type { Settings } from '../types';

function SettingsForm({ initial }: { initial: Settings }) {
  const { confirm, notify } = useUi();
  const queryClient = useQueryClient();
  const [settings, setSettings] = useState(initial);
  const [providerStatus, setProviderStatus] = useState<{ ok: boolean; message: string } | null>(null);
  const availability = useMutation({
    mutationFn: () =>
      api.availability(settings.provider, {
        anthropic_model: settings.anthropic_model,
        gemini_model: settings.gemini_model,
        ollama_model: settings.ollama_model,
      }),
    onSuccess: setProviderStatus,
    onError: (cause) => notify(cause.message, 'negative'),
  });
  const save = useMutation({
    mutationFn: async () => {
      const provider = settings.providers.find((item) => item.key === settings.provider);
      let cloudConfirmed = false;
      if (provider && !provider.is_local && !settings.cloud_consent_at) {
        cloudConfirmed = await confirm({
          title: 'Use a cloud provider?',
          message: `${provider.label} is a cloud service. Generating sends the job posting and selected profile facts (never contact details) to the provider. You will be asked again before every request.`,
          ok: 'I understand',
        });
        if (!cloudConfirmed) throw new Error('Cloud provider selection cancelled.');
      }
      return api.saveSettings({
        provider: settings.provider,
        reminder_days: settings.reminder_days,
        anthropic_model: settings.anthropic_model,
        gemini_model: settings.gemini_model,
        ollama_model: settings.ollama_model,
        cloud_consent_confirmed: cloudConfirmed,
      });
    },
    onSuccess: (next) => {
      setSettings(next);
      notify('Settings saved.');
      void queryClient.invalidateQueries({ queryKey: ['meta'] });
    },
    onError: (cause) => notify(cause instanceof Error ? cause.message : 'Could not save settings.', 'negative'),
  });

  return (
    <div className="page">
      <PageHeader title="Settings" subtitle="Choose where AI runs, tune reminders and manage your data." actions={<button className="button primary" disabled={save.isPending} onClick={() => save.mutate()}><Save /> Save settings</button>} />
      <Card>
        <CardHeader title="Language model provider" subtitle="Local options keep everything on this computer. Cloud options send the posting and selected profile facts, never contact details." icon={<Settings2 />} />
        <div className="provider-grid" role="radiogroup">
          {settings.providers.map((provider) => (
            <button
              aria-checked={settings.provider === provider.key}
              className={`provider-choice ${settings.provider === provider.key ? 'active' : ''}`}
              key={provider.key}
              onClick={() => setSettings({ ...settings, provider: provider.key })}
              role="radio"
            >
              <span className={`icon-tile tone-${provider.is_local ? 'mint' : 'amber'}`}>{provider.is_local ? <ShieldCheck /> : <Cloud />}</span>
              <span className="provider-copy"><strong>{provider.label}</strong><span>{provider.description}</span></span>
              <Pill tone={provider.is_local ? 'mint' : 'amber'}>{provider.is_local ? 'Local' : 'Cloud'}</Pill>
              <span className="radio-dot">{settings.provider === provider.key && <span />}</span>
            </button>
          ))}
        </div>
        <details className="card expansion models-expansion">
          <summary><Settings2 /> Models</summary>
          <div className="form-grid-3">
            <Field label="Anthropic model"><input value={settings.anthropic_model ?? ''} onChange={(event) => setSettings({ ...settings, anthropic_model: event.target.value || null })} /></Field>
            <Field label="Gemini model"><input value={settings.gemini_model ?? ''} onChange={(event) => setSettings({ ...settings, gemini_model: event.target.value || null })} /></Field>
            <Field label="Ollama model"><input value={settings.ollama_model ?? ''} onChange={(event) => setSettings({ ...settings, ollama_model: event.target.value || null })} /></Field>
          </div>
          <p className="api-key-note"><KeyRound /> API keys are read from environment variables / .env only and are never stored in the database.</p>
        </details>
        <div className="inline-actions">
          <button className="button secondary" disabled={availability.isPending} onClick={() => availability.mutate()}><Network /> Check availability</button>
          {providerStatus && <Pill tone={providerStatus.ok ? 'mint' : 'rose'}>{providerStatus.message}</Pill>}
        </div>
      </Card>
      <Card>
        <CardHeader title="Follow-up reminders" subtitle="Applications in 'Applied' without an update get flagged on the dashboard" icon={<Bell />} tone="amber" />
        <Field label="Remind me after (days)" className="short-field">
          <input min={1} max={365} type="number" value={settings.reminder_days} onChange={(event) => setSettings({ ...settings, reminder_days: Number(event.target.value) })} />
        </Field>
      </Card>
      <DataCard />
      <Callout kind="info" title="Your data stays local">
        Template mode and Ollama do not send application data off this machine. Cloud providers receive only the job posting and selected profile facts when you explicitly confirm each request.
      </Callout>
      <div className="mobile-save"><button className="button primary wide" onClick={() => save.mutate()}><Save /> Save settings</button></div>
    </div>
  );
}

function DataCard() {
  const { data } = useQuery({ queryKey: ['meta'], queryFn: api.meta });
  const { notify } = useUi();
  const backup = useMutation({
    mutationFn: api.backup,
    onSuccess: (result) => notify(result.path ? `Backup written to ${result.path}` : 'Nothing to back up yet.'),
    onError: (cause) => notify(cause.message, 'negative'),
  });
  return (
    <Card>
      <CardHeader title="Your data" subtitle="Everything stays in this folder. Nothing is synced or uploaded unless you choose a cloud model provider." icon={<FolderOpen />} tone="teal" />
      {data && <div className="path-list">
        <div><span>Data folder</span><code>{data.data_folder}</code></div>
        <div><span>Database</span><code>{data.database}</code></div>
        <div><span>Exports</span><code>{data.exports}</code></div>
      </div>}
      <button className="button secondary" disabled={backup.isPending} onClick={() => backup.mutate()}><DatabaseBackup /> Back up database now</button>
    </Card>
  );
}

export function SettingsPage() {
  const { data, isLoading, error } = useQuery({ queryKey: ['settings'], queryFn: api.settings });
  if (isLoading) return <Loading />;
  if (error) return <ErrorState error={error} />;
  return data ? <SettingsForm initial={data} /> : null;
}
