import type {
  Assessment,
  Dashboard,
  DocumentRecord,
  ImportPreview,
  Indicator,
  MetricsData,
  Project,
  Report,
  RiskFinding
} from './types';

const BASE = (
  import.meta.env.VITE_API_BASE_URL ||
  'http://127.0.0.1:8000/api/v1'
).replace(/\/$/, '');

async function request<T>(
  path: string,
  init: RequestInit = {}
): Promise<T> {
  const headers = new Headers(init.headers);

  if (!(init.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json');
  }

  const response = await fetch(`${BASE}${path}`, {
    ...init,
    headers
  });

  if (!response.ok) {
    let detail = '';

    try {
      const body = await response.json();
      detail = body.detail || body.message || JSON.stringify(body);
    } catch {
      detail = await response.text();
    }

    throw new Error(
      `${response.status} ${response.statusText}${detail ? `: ${detail}` : ''}`
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json();
}

const enc = encodeURIComponent;

const importForm = (
  file: File,
  asOf: string,
  dateOrder: string,
  mapping?: Record<string, string>
) => {
  const form = new FormData();

  form.append('file', file);
  form.append('as_of', asOf);
  form.append('date_order', dateOrder);

  if (mapping) {
    form.append('mapping', JSON.stringify(mapping));
  }

  return form;
};

const unwrap = <T,>(x: any): T =>
  (Array.isArray(x) ? x : (x?.items ?? x?.results ?? x?.data ?? x)) as T;

export const api = {
  base: BASE,

  projects: async () =>
    unwrap<Project[]>(await request<any>('/projects')),

  createProject: (data: Partial<Project>) =>
    request<Project>('/projects', {
      method: 'POST',
      body: JSON.stringify(data)
    }),

  // Get documents belonging to a project
  documents: async (projectId: string) =>
    unwrap<DocumentRecord[]>(
      await request<any>(
        `/documents/project/${enc(projectId)}`
      )
    ),

  // Save project metrics
  saveMetrics: (
    projectId: string,
    payload: Record<string, unknown>
  ) =>
    request<any>(`/projects/${enc(projectId)}/metrics`, {
      method: 'POST',
      body: JSON.stringify(payload)
    }),

  // Upload project documents
  upload: async (
    projectId: string,
    files: File[],
    category: string
  ) => {
    const form = new FormData();

    files.forEach(f => form.append('files', f));
    form.append('category', category);

    return request<any>(
      `/projects/${enc(projectId)}/documents`,
      {
        method: 'POST',
        body: form
      }
    );
  },

  latestAssessment: (projectId: string) =>
    request<Assessment | null>(
      `/projects/${enc(projectId)}/assessments/latest`
    ),

  runAssessment: (projectId: string) =>
    request<any>(
      `/projects/${enc(projectId)}/assessments`,
      {
        method: 'POST',
        body: JSON.stringify({})
      }
    ),

  risks: async (assessmentId: string) =>
    unwrap<RiskFinding[]>(
      await request<any>(
        `/assessments/${enc(assessmentId)}/risks`
      )
    ),

  review: (
    riskId: string,
    status: string,
    note: string,
    likelihood?: number,
    impact?: number
  ) =>
    request<RiskFinding>(
      `/risks/${enc(riskId)}/review`,
      {
        method: 'POST',
        body: JSON.stringify({
          review_status: status,
          reviewer_note: note,
          likelihood,
          impact
        })
      }
    ),

  report: (projectId: string) =>
    request<Report>(`/projects/${enc(projectId)}/report`),

  dashboard: () =>
    request<Dashboard>('/dashboard'),

  risk: (riskId: string) =>
    request<RiskFinding>(`/risks/${enc(riskId)}`),

  extract: (documentId: string) =>
    request<{ indicators: Indicator[] }>(
      `/documents/${enc(documentId)}/extract`,
      { method: 'POST' }
    ),

  indicators: (documentId: string) =>
    request<{ indicators: Indicator[] }>(
      `/documents/${enc(documentId)}/indicators`
    ),

  deleteDocument: (documentId: string) =>
    request<unknown>(
      `/documents/${enc(documentId)}`,
      { method: 'DELETE' }
    ),

  metrics: (projectId: string) =>
    request<MetricsData>(
      `/projects/${enc(projectId)}/metrics`
    ),

  deleteSnapshot: (
    projectId: string,
    snapshotId: string
  ) =>
    request<MetricsData>(
      `/projects/${enc(projectId)}/metrics/${enc(snapshotId)}`,
      { method: 'DELETE' }
    ),

  previewImport: (
    projectId: string,
    file: File,
    asOf: string,
    dateOrder: string,
    mapping?: Record<string, string>
  ) =>
    request<ImportPreview>(
      `/projects/${enc(projectId)}/metrics/import/preview`,
      {
        method: 'POST',
        body: importForm(file, asOf, dateOrder, mapping)
      }
    ),

  commitImport: (
    projectId: string,
    file: File,
    asOf: string,
    dateOrder: string,
    mapping?: Record<string, string>
  ) =>
    request<unknown>(
      `/projects/${enc(projectId)}/metrics/import`,
      {
        method: 'POST',
        body: importForm(file, asOf, dateOrder, mapping)
      }
    ),

  // Jira integration
  jiraImport: (projectId: string, jiraUrl: string) => {
    const form = new FormData();

    form.append('jira_url', jiraUrl);

    return request<any>(
      `/projects/${enc(projectId)}/metrics/jira`,
      {
        method: 'POST',
        body: form
      }
    );
  }
};