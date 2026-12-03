/**
 * HTTP client for the Nexus backend.
 *
 * The base URL defaults to the local backend; it can be overridden at runtime
 * (stored in localStorage) from the Settings screen. All helpers throw an
 * `ApiError` (status + detail) on a non-2xx response so screens can react.
 */

import type {
  AgentLimits,
  AgentRequest,
  AgentResult,
  ApprovalRecord,
  AuditEntry,
  AutonomyStatus,
  ChatMessage,
  ChatResponse,
  ConfigRecord,
  ConversationTurn,
  CoordinationResult,
  Delegation,
  Diagnosis,
  DocumentTemplate,
  FileListing,
  FileText,
  FullHealthResponse,
  HealthResponse,
  JobRecord,
  MarketplaceEntry,
  MemoryHit,
  MemoryStatus,
  ModelInfo,
  PermissionState,
  PluginInfo,
  PreferenceRecord,
  ProjectContext,
  ProjectRecord,
  ProviderInfo,
  ProviderTestResult,
  RemoteStatus,
  ScheduleEntry,
  SkillInfo,
  SpecialistInfo,
  StreamEvent,
  StudioStatus,
  TaskRecord,
  TaskRoute,
  ToolListResponse,
  ToolRunResponse,
  WorkflowDefinition,
  WorkflowRun,
} from "./types";

const STORAGE_KEY = "nexus.apiBase";
const DEFAULT_BASE =
  (import.meta.env.VITE_NEXUS_API as string | undefined) ??
  "http://127.0.0.1:8765/api";

export function getApiBase(): string {
  try {
    return localStorage.getItem(STORAGE_KEY) || DEFAULT_BASE;
  } catch {
    return DEFAULT_BASE;
  }
}

export function setApiBase(value: string): void {
  try {
    if (value) localStorage.setItem(STORAGE_KEY, value);
    else localStorage.removeItem(STORAGE_KEY);
  } catch {
    /* ignore storage errors (private mode) */
  }
}

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${getApiBase()}${path}`, {
      headers: {
        "Content-Type": "application/json",
        ...(init.headers ?? {}),
      },
      ...init,
    });
  } catch (err) {
    throw new ApiError(0, `Cannot reach the Nexus backend. ${String(err)}`);
  }

  const text = await response.text();
  const payload = text ? safeParse(text) : null;

  if (!response.ok) {
    const detail =
      (payload && typeof payload === "object" && "detail" in payload
        ? String((payload as { detail: unknown }).detail)
        : text) || response.statusText;
    throw new ApiError(response.status, detail);
  }
  return payload as T;
}

function safeParse(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: JSON.stringify(body ?? {}) }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PUT", body: JSON.stringify(body ?? {}) }),
  del: <T>(path: string) => request<T>(path, { method: "DELETE" }),
};

/**
 * Stream a Server-Sent Events endpoint (`/chat/stream`, `/agent/stream`).
 *
 * Each SSE `data:` line is a JSON object (StreamEvent or AgentEvent) passed to
 * `onEvent`. Returns when the stream ends; throws on a network error.
 */
export async function streamSSE(
  path: string,
  body: unknown,
  onEvent: (event: Record<string, unknown>) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${getApiBase()}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal,
  });

  if (!response.ok || !response.body) {
    const text = await response.text().catch(() => "");
    throw new ApiError(response.status, text || response.statusText);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let index = buffer.indexOf("\n\n");
    while (index !== -1) {
      const raw = buffer.slice(0, index);
      buffer = buffer.slice(index + 2);
      handleSSEBlock(raw, onEvent);
      index = buffer.indexOf("\n\n");
    }
  }
  if (buffer.trim()) handleSSEBlock(buffer, onEvent);
}

function handleSSEBlock(
  block: string,
  onEvent: (event: Record<string, unknown>) => void,
): void {
  const dataLines = block
    .split(/\r?\n/)
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice(5).trimStart());
  if (!dataLines.length) return;
  const data = dataLines.join("\n");
  try {
    onEvent(JSON.parse(data) as Record<string, unknown>);
  } catch {
    /* ignore malformed frames */
  }
}

// --- resource helpers -----------------------------------------------------

export const nexus = {
  health: () => api.get<HealthResponse>("/health"),
  healthFull: () => api.get<FullHealthResponse>("/health/full"),

  providers: {
    list: () => api.get<ProviderInfo[]>("/providers"),
    tasks: () => api.get<Record<string, TaskRoute>>("/providers/tasks"),
    models: (provider?: string) =>
      api.get<ModelInfo[]>(
        provider ? `/providers/models?provider=${encodeURIComponent(provider)}` : "/providers/models",
      ),
    test: (id: string) => api.post<ProviderTestResult>(`/providers/${id}/test`),
    setKey: (id: string, apiKey: string) =>
      api.put<ProviderInfo>(`/providers/${id}/key`, { api_key: apiKey }),
    clearKey: (id: string) => api.del<ProviderInfo>(`/providers/${id}/key`),
    setDefault: (id: string) => api.put<ProviderInfo>("/providers/default", { provider: id }),
    setModel: (id: string, model: string) =>
      api.put<ProviderInfo>(`/providers/${id}/model`, { model }),
  },

  chat: {
    send: (payload: { messages: ChatMessage[]; provider?: string; model?: string }) =>
      api.post<ChatResponse>("/chat", payload),
    stream: (
      payload: { messages: ChatMessage[]; provider?: string; model?: string },
      onEvent: (e: StreamEvent) => void,
      signal?: AbortSignal,
    ) => streamSSE("/chat/stream", payload, (e) => onEvent(e as unknown as StreamEvent), signal),
  },

  agent: {
    run: (payload: AgentRequest) => api.post<AgentResult>("/agent/run", payload),
    limits: () => api.get<AgentLimits>("/agent/limits"),
    cancel: (runId: string) => api.post<{ run_id: string; cancelled: boolean }>(`/agent/runs/${runId}/cancel`),
    stream: (
      payload: AgentRequest,
      onEvent: (e: Record<string, unknown>) => void,
      signal?: AbortSignal,
    ) => streamSSE("/agent/stream", payload, onEvent, signal),
  },

  tools: {
    list: (category?: string, query?: string) => {
      const params = new URLSearchParams();
      if (category) params.set("category", category);
      if (query) params.set("query", query);
      const qs = params.toString();
      return api.get<ToolListResponse>(`/tools${qs ? `?${qs}` : ""}`);
    },
    run: (name: string, args: Record<string, unknown>) =>
      api.post<ToolRunResponse>(`/tools/${name}/run`, { arguments: args }),
  },

  permissions: {
    get: () => api.get<PermissionState>("/permissions"),
    update: (patch: Partial<PermissionState>) => api.put<PermissionState>("/permissions", patch),
    pending: () => api.get<ApprovalRecord[]>("/permissions/approvals"),
    history: (limit = 50) => api.get<ApprovalRecord[]>(`/permissions/approvals/history?limit=${limit}`),
    decide: (id: string, approved: boolean, note?: string) =>
      api.post<{ resolved: boolean }>(`/permissions/approvals/${id}`, { approved, note }),
    audit: (limit = 50) => api.get<AuditEntry[]>(`/permissions/audit?limit=${limit}`),
  },

  skills: {
    list: () => api.get<SkillInfo[]>("/skills"),
    get: (id: string) => api.get<SkillInfo>(`/skills/${id}`),
    select: (task: string) =>
      api.get<unknown[]>(`/skills/select?task=${encodeURIComponent(task)}`),
    test: (id: string) => api.post<Record<string, unknown>>(`/skills/${id}/test`),
    remove: (id: string) =>
      api.del<Record<string, unknown>>(`/skills/${id}?confirm=true`),
  },

  memory: {
    status: () => api.get<MemoryStatus>("/memory/status"),
    projects: () => api.get<{ projects: ProjectRecord[]; count: number }>("/memory/projects"),
    project: (name: string) => api.get<ProjectRecord>(`/memory/projects/${name}`),
    preferences: () => api.get<{ preferences: PreferenceRecord[]; count: number }>("/memory/preferences"),
    tasks: () => api.get<{ tasks: TaskRecord[]; count: number }>("/memory/tasks"),
    config: () => api.get<{ config: ConfigRecord[]; count: number }>("/memory/config"),
    conversation: () => api.get<{ turns: ConversationTurn[]; count: number }>("/memory/conversation"),
    recall: (query: string, limit = 8) =>
      api.post<{ hits: MemoryHit[]; count: number }>("/memory/recall", { query, limit }),
    context: (project: string, query = "") =>
      api.post<ProjectContext>("/memory/context", { project, query }),
  },

  media: {
    status: () => api.get<StudioStatus>("/media/status"),
    profiles: () => api.get<Record<string, unknown>>("/media/profiles"),
    capabilities: () => api.get<Record<string, unknown>>("/media/capabilities"),
    renders: () => api.get<Record<string, unknown>>("/media/renders"),
    inspect: (path: string) => api.post<Record<string, unknown>>("/media/inspect", { path }),
    cancel: (jobId: string) => api.post<Record<string, unknown>>(`/media/renders/${jobId}/cancel`),
  },

  images: {
    status: () => api.get<StudioStatus>("/images/status"),
    profiles: () => api.get<Record<string, unknown>>("/images/profiles"),
    capabilities: () => api.get<Record<string, unknown>>("/images/capabilities"),
    inspect: (path: string) => api.post<Record<string, unknown>>("/images/inspect", { path }),
  },

  documents: {
    status: () => api.get<StudioStatus>("/documents/status"),
    templates: () => api.get<{ templates: DocumentTemplate[]; count: number }>("/documents/templates"),
    inspect: (path: string) => api.post<Record<string, unknown>>("/documents/inspect", { path }),
  },

  files: {
    list: (path = ".") =>
      api.get<FileListing>(`/files/list?path=${encodeURIComponent(path)}`),
    read: (path: string, maxBytes = 20000) =>
      api.get<FileText>(
        `/files/read?path=${encodeURIComponent(path)}&max_bytes=${maxBytes}`,
      ),
  },

  autonomy: {
    status: () => api.get<AutonomyStatus>("/autonomy/status"),
    specialists: () =>
      api.get<{ specialists: SpecialistInfo[]; count: number }>("/autonomy/specialists"),
    plan: (message: string) =>
      api.post<{ delegations: Delegation[]; count: number }>("/autonomy/plan", { message }),
    coordinate: (message: string, goal?: string) =>
      api.post<CoordinationResult>("/autonomy/coordinate", { message, goal: goal ?? null }),
    workflows: (query?: string) =>
      api.get<{ workflows: WorkflowDefinition[]; count: number }>(
        query ? `/autonomy/workflows?query=${encodeURIComponent(query)}` : "/autonomy/workflows",
      ),
    workflow: (id: string) => api.get<WorkflowDefinition>(`/autonomy/workflows/${id}`),
    runWorkflow: (id: string) => api.post<WorkflowRun>(`/autonomy/workflows/${id}/run`),
    jobs: (status?: string, limit = 50) => {
      const params = new URLSearchParams({ limit: String(limit) });
      if (status) params.set("status", status);
      return api.get<{ jobs: JobRecord[]; count: number }>(`/autonomy/jobs?${params.toString()}`);
    },
    job: (id: string) => api.get<JobRecord>(`/autonomy/jobs/${id}`),
    submitCoordination: (message: string, goal?: string) =>
      api.post<JobRecord>("/autonomy/jobs/coordination", { message, goal: goal ?? null }),
    submitWorkflow: (workflowId: string, label = "") =>
      api.post<JobRecord>("/autonomy/jobs/workflow", { workflow_id: workflowId, label }),
    cancelJob: (id: string) =>
      api.post<{ cancelled: string }>(`/autonomy/jobs/${id}/cancel`),
    deleteJob: (id: string) => api.del<{ deleted: string }>(`/autonomy/jobs/${id}`),
    schedules: () =>
      api.get<{ schedules: ScheduleEntry[]; count: number }>("/autonomy/schedules"),
    addSchedule: (payload: {
      workflow_id: string;
      interval_seconds: number;
      label?: string;
      first_delay_seconds?: number | null;
      enabled?: boolean;
    }) => api.post<ScheduleEntry>("/autonomy/schedules", payload),
    removeSchedule: (id: string) =>
      api.del<{ removed: string }>(`/autonomy/schedules/${id}`),
    setScheduleEnabled: (id: string, enabled: boolean) =>
      api.post<ScheduleEntry>(`/autonomy/schedules/${id}/enabled?enabled=${enabled}`),
    diagnose: (error: string, context = "") =>
      api.post<Diagnosis>("/autonomy/diagnose", { error, context }),
    marketplace: () =>
      api.get<{ skills: MarketplaceEntry[]; count: number }>("/autonomy/marketplace"),
    marketplaceInstalled: () =>
      api.get<{ skills: MarketplaceEntry[]; count: number }>("/autonomy/marketplace/installed"),
    marketplaceSearch: (q: string) =>
      api.get<{ skills: MarketplaceEntry[]; count: number }>(
        `/autonomy/marketplace/search?q=${encodeURIComponent(q)}`,
      ),
    installSkill: (id: string, overwrite = false) =>
      api.post<MarketplaceEntry>(
        `/autonomy/marketplace/${id}/install?overwrite=${overwrite}`,
      ),
    removeSkill: (id: string) =>
      api.del<{ removed: string }>(`/autonomy/marketplace/${id}?confirm=true`),
    plugins: () =>
      api.get<{ plugins: PluginInfo[]; count: number; allowed: boolean }>("/autonomy/plugins"),
    loadPlugins: () =>
      api.post<{ plugins: PluginInfo[]; count: number }>("/autonomy/plugins/load"),
    remote: () => api.get<RemoteStatus>("/autonomy/remote"),
  },
};

/** Absolute URL for a workspace file's raw bytes (image/video/PDF previews). */
export function fileUrl(path: string): string {
  return `${getApiBase()}/files/download?path=${encodeURIComponent(path)}`;
}
