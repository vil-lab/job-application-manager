import type {
  Application,
  ApplicationInput,
  ApplicationListItem,
  Dashboard,
  Duplicate,
  GenerationOptions,
  Letters,
  Meta,
  Profile,
  Settings,
} from './types';

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(status: number, detail: unknown) {
    const message =
      typeof detail === 'string'
        ? detail
        : detail && typeof detail === 'object' && 'message' in detail
          ? String(detail.message)
          : 'The request failed.';
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...init?.headers,
    },
  });
  if (!response.ok) {
    let detail: unknown = `Request failed with status ${response.status}.`;
    try {
      const payload = (await response.json()) as { detail?: unknown };
      detail = payload.detail ?? detail;
    } catch {
      // Keep the status-based message.
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function json(init: RequestInit, body: unknown): RequestInit {
  return { ...init, body: JSON.stringify(body) };
}

export const api = {
  meta: () => request<Meta>('/api/meta'),
  dashboard: () => request<Dashboard>('/api/dashboard'),
  applications: (params: URLSearchParams) =>
    request<ApplicationListItem[]>(`/api/applications?${params}`),
  application: (id: number) => request<Application>(`/api/applications/${id}`),
  duplicates: (data: Pick<ApplicationInput, 'company' | 'job_title' | 'url'>) => {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(data)) if (value) params.set(key, value);
    return request<Duplicate[]>(`/api/applications/duplicates?${params}`);
  },
  createApplication: (body: unknown) =>
    request<Application>('/api/applications', json({ method: 'POST' }, body)),
  updateApplication: (id: number, body: ApplicationInput) =>
    request<Application>(`/api/applications/${id}`, json({ method: 'PUT' }, body)),
  updatePosting: (id: number, body: unknown) =>
    request<Application>(
      `/api/applications/${id}/posting`,
      json({ method: 'PUT' }, body),
    ),
  changeStatus: (id: number, body: unknown) =>
    request<Application>(
      `/api/applications/${id}/status`,
      json({ method: 'POST' }, body),
    ),
  followUp: (id: number) =>
    request<Application>(`/api/applications/${id}/follow-up`, { method: 'POST' }),
  deleteApplication: (id: number) =>
    request<void>(`/api/applications/${id}`, { method: 'DELETE' }),
  extract: (body: unknown) =>
    request<{ parsed: Record<string, unknown>; normalized_text: string }>(
      '/api/postings/extract',
      json({ method: 'POST' }, body),
    ),
  profile: () => request<Profile | null>('/api/profile'),
  saveContact: (body: unknown) =>
    request<Profile>('/api/profile/contact', json({ method: 'PUT' }, body)),
  savePreferences: (body: unknown) =>
    request<Profile>('/api/profile/preferences', json({ method: 'PUT' }, body)),
  profileCreate: (kind: string, body: unknown) =>
    request<Profile>(`/api/profile/${kind}`, json({ method: 'POST' }, body)),
  profileUpdate: (kind: string, id: number, body: unknown) =>
    request<Profile>(`/api/profile/${kind}/${id}`, json({ method: 'PUT' }, body)),
  profileDelete: (kind: string, id: number) =>
    request<void>(`/api/profile/${kind}/${id}`, { method: 'DELETE' }),
  profileYaml: async () => (await request<{ text: string }>('/api/profile/yaml')).text,
  validateYaml: (text: string) =>
    request('/api/profile/yaml/validate', json({ method: 'POST' }, { text })),
  importYaml: (text: string) =>
    request<Profile>('/api/profile/yaml', json({ method: 'PUT' }, { text })),
  settings: () => request<Settings>('/api/settings'),
  saveSettings: (body: unknown) =>
    request<Settings>('/api/settings', json({ method: 'PUT' }, body)),
  availability: (provider: string, models: Pick<
    Settings,
    'anthropic_model' | 'gemini_model' | 'ollama_model'
  >) =>
    request<{ ok: boolean; message: string }>(`/api/settings/availability/${provider}`, {
      ...json(
        { method: 'POST' },
        models,
      ),
    }),
  backup: () =>
    request<{ path: string | null }>('/api/settings/backup', { method: 'POST' }),
  letters: (id: number) => request<Letters>(`/api/applications/${id}/letters`),
  generate: (id: number, options: GenerationOptions, useTemplate: boolean, cloud: boolean) =>
    request<{ version: Letters['versions'][number]; notes: string[] }>(
      `/api/applications/${id}/letters`,
      json(
        { method: 'POST' },
        { options, use_template: useTemplate, cloud_confirmed: cloud },
      ),
    ),
  editLetter: (appId: number, versionId: number, body: string) =>
    request<{ version: Letters['versions'][number] }>(
      `/api/applications/${appId}/letters/${versionId}/edit`,
      json({ method: 'POST' }, { body }),
    ),
  finalizeLetter: (appId: number, versionId: number, acknowledge: boolean) =>
    request(
      `/api/applications/${appId}/letters/${versionId}/finalize`,
      json({ method: 'POST' }, { acknowledge }),
    ),
};

export async function download(path: string, body?: unknown): Promise<string> {
  const response = await fetch(path, body ? json({ method: 'POST' }, body) : undefined);
  if (!response.ok) {
    let detail: unknown = `Download failed with status ${response.status}.`;
    try {
      detail = (await response.json() as { detail?: unknown }).detail ?? detail;
    } catch {
      // Keep the status-based message.
    }
    throw new ApiError(response.status, detail);
  }
  const blob = await response.blob();
  const disposition = response.headers.get('content-disposition') ?? '';
  const filename = /filename="?([^"]+)"?/i.exec(disposition)?.[1] ?? 'download';
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
  return filename;
}
