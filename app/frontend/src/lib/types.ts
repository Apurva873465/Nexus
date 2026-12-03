/**
 * TypeScript mirrors of the Nexus backend schemas (Phases 1-10).
 *
 * These are intentionally structural: they describe the JSON the FastAPI
 * routers return so the UI can stay type-safe without a code generator.
 */

// --- shared ---------------------------------------------------------------

export type PermissionLevel = "SAFE" | "LOW" | "MODERATE" | "HIGH" | "CRITICAL";

export interface ApiError {
  detail: string;
  status: number;
}

// --- health ---------------------------------------------------------------

/** Liveness probe (``GET /health``). */
export interface HealthResponse {
  status: string;
  app: string;
  version: string;
  env: string;
  time: string;
}

/** Readiness probe (``GET /health/full``); ``checks`` is a name -> ok map. */
export interface FullHealthResponse {
  status: string;
  checks: Record<string, boolean>;
  app: string;
  version: string;
  root: string;
  time: string;
}

// --- llm / providers ------------------------------------------------------

export type ChatRole = "system" | "user" | "assistant" | "tool";

export interface ChatMessage {
  role: ChatRole;
  content: string;
  name?: string | null;
  tool_calls?: ToolCall[] | null;
  tool_call_id?: string | null;
}

export interface ToolCallFunction {
  name: string;
  arguments: string;
}

export interface ToolCall {
  id: string;
  type: "function";
  function: ToolCallFunction;
}

export interface ChatRequest {
  messages: ChatMessage[];
  provider?: string | null;
  model?: string | null;
  task?: string | null;
  temperature?: number | null;
  max_tokens?: number | null;
  stream?: boolean;
}

export interface Usage {
  prompt_tokens?: number | null;
  completion_tokens?: number | null;
  total_tokens?: number | null;
}

export interface ChatResponse {
  provider: string;
  model: string;
  content: string;
  finish_reason?: string | null;
  usage?: Usage | null;
  latency_ms?: number | null;
  tool_calls?: ToolCall[] | null;
}

export interface StreamEvent {
  type: "start" | "delta" | "done" | "error";
  content: string;
  provider?: string | null;
  model?: string | null;
  finish_reason?: string | null;
  error?: string | null;
}

export interface ProviderInfo {
  id: string;
  label: string;
  type: string;
  base_url: string;
  enabled: boolean;
  has_api_key: boolean;
  is_default: boolean;
  default_model?: string | null;
  capabilities: string[];
  status: string;
  last_checked?: string | null;
  last_error?: string | null;
}

export interface ModelInfo {
  id: string;
  name: string;
  provider: string;
  size?: number | null;
  modified_at?: string | null;
}

export interface ProviderTestResult {
  provider: string;
  ok: boolean;
  message: string;
  latency_ms?: number | null;
  models: string[];
}

/** Per-task routing entry: which provider/model handles a task type. */
export interface TaskRoute {
  provider: string;
  model?: string | null;
}

// --- agent ----------------------------------------------------------------

export type AgentStatus =
  | "completed"
  | "partial"
  | "failed"
  | "cancelled"
  | "denied";

export interface AgentRequest {
  message: string;
  history?: ChatMessage[];
  provider?: string | null;
  model?: string | null;
  conversation_id?: string | null;
  max_steps?: number | null;
  run_id?: string | null;
}

export interface AgentEvent {
  type: string;
  message: string;
  data: Record<string, unknown>;
  timestamp: string;
}

export type StepStatus = "pending" | "running" | "done" | "failed" | "skipped";

export interface CapturedToolCall {
  id: string;
  name: string;
  arguments: Record<string, unknown>;
  ok: boolean;
  output: string;
  error?: string | null;
  latency_ms?: number | null;
  denied: boolean;
}

export interface StepResult {
  step_id: string;
  description: string;
  status: StepStatus;
  output: string;
  tool_calls: CapturedToolCall[];
  iterations: number;
  error?: string | null;
  duration_ms: number;
}

export interface SkillMatch {
  skill_id: string;
  name: string;
  description?: string;
  score?: number;
  reason?: string;
}

export interface AgentResult {
  run_id: string;
  status: AgentStatus;
  output: string;
  goal: string;
  plan: { id: string; description: string; status?: string }[];
  steps: StepResult[];
  tool_calls: number;
  iterations: number;
  duration_ms: number;
  completed: boolean;
  issues: string[];
  error?: string | null;
  skills: SkillMatch[];
  events: AgentEvent[];
}

export interface AgentLimits {
  limits: {
    max_steps: number;
    max_iterations_per_step: number;
    max_tool_calls: number;
    max_tool_retries: number;
    max_model_retries: number;
    timeout_seconds: number;
  };
  policy: Record<string, unknown>;
}

// --- tools ----------------------------------------------------------------

export interface ToolSpec {
  name: string;
  description: string;
  parameters: Record<string, unknown>;
  permission_level: PermissionLevel;
  category: string;
}

export interface ToolListResponse {
  tools: ToolSpec[];
  categories: Record<string, string[]>;
  count: number;
}

export interface ToolRunResponse {
  tool: string;
  ok: boolean;
  output: string;
  error?: string | null;
  denied: boolean;
  approval?: Record<string, unknown> | null;
  latency_ms: number;
  category: string;
  level: string;
}

// --- permissions ----------------------------------------------------------

export interface PermissionState {
  mode: string;
  auto_approve_max: string;
  denied_tools: string[];
  allowed_tools: string[] | null;
  approval_timeout: number;
  policy: Record<string, unknown>;
}

export interface ApprovalRecord {
  id: string;
  tool_name?: string;
  status: string;
  requested_at?: string;
  decided_at?: string;
  decided_by?: string;
  note?: string | null;
  reason?: string | null;
  arguments?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface AuditEntry {
  run_id?: string;
  tool_name?: string;
  ok?: boolean;
  denied?: boolean;
  latency_ms?: number;
  level?: string;
  created_at?: string;
  arguments?: Record<string, unknown>;
  [key: string]: unknown;
}

// --- skills ---------------------------------------------------------------

export interface SkillInfo {
  id: string;
  name: string;
  description: string;
  version?: string;
  author?: string;
  tags?: string[];
  enabled?: boolean;
  requires_tools?: string[];
  [key: string]: unknown;
}

// --- memory / projects ----------------------------------------------------

export interface ProjectRecord {
  name: string;
  title: string;
  description: string;
  status: string;
  root_path: string;
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface MemoryEntry {
  id: string;
  project: string;
  kind: string;
  text: string;
  tags: string[];
  source: string;
  importance: number;
  created_at: string;
  updated_at: string;
}

export interface MemoryHit {
  entry: MemoryEntry;
  score: number;
}

export interface PreferenceRecord {
  key: string;
  value: string;
  scope: string;
  approved: boolean;
  source: string;
  updated_at: string;
}

export interface TaskRecord {
  id: string;
  project: string;
  title: string;
  description: string;
  status: string;
  detail: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface ConfigRecord {
  key: string;
  value: string;
  scope: string;
  updated_at: string;
}

export interface ConversationTurn {
  id: string;
  project: string;
  session_id: string;
  role: string;
  content: string;
  created_at: string;
  metadata: Record<string, unknown>;
}

export interface MemoryStatus {
  enabled: boolean;
  available: boolean;
  db_path?: string | null;
  engine?: {
    available: boolean;
    max_context: number;
    default_method: string;
    counts: Record<string, number>;
  } | null;
}

export interface ProjectContext {
  project?: ProjectRecord | null;
  text: string;
  memories: MemoryEntry[];
  tasks: TaskRecord[];
  preferences: PreferenceRecord[];
  [key: string]: unknown;
}

// --- media / images / documents ------------------------------------------

export interface StudioStatus {
  enabled: boolean;
  available: boolean;
  [key: string]: unknown;
}

export interface Capability {
  id: string;
  name: string;
  description?: string;
  [key: string]: unknown;
}

export interface ProfileInfo {
  id: string;
  name: string;
  [key: string]: unknown;
}

export interface DocumentTemplate {
  id: string;
  name: string;
  kind?: string;
  [key: string]: unknown;
}

// --- autonomy (Phase 13) --------------------------------------------------

export type AgentRole = "general" | "research" | "coding" | "media" | "quality";

export type JobStatus = "queued" | "running" | "completed" | "failed" | "cancelled";

export interface SpecialistInfo {
  role: AgentRole;
  name: string;
  description: string;
}

export interface Delegation {
  role: AgentRole;
  instruction: string;
  depends_on: string[];
}

export interface SpecialistResult {
  role: AgentRole;
  instruction: string;
  status: string;
  output: string;
  tool_calls: number;
  issues: string[];
  error?: string | null;
  duration_ms: number;
}

export interface CoordinationResult {
  goal: string;
  status: string;
  output: string;
  results: SpecialistResult[];
  completed: boolean;
  issues: string[];
  quality_summary: string;
  duration_ms: number;
}

export interface WorkflowStep {
  id: string;
  role: AgentRole;
  instruction: string;
  depends_on: string[];
}

export interface WorkflowDefinition {
  id: string;
  name: string;
  description: string;
  steps: WorkflowStep[];
  tags: string[];
}

export interface WorkflowRun {
  workflow_id: string;
  status: string;
  steps: SpecialistResult[];
  output: string;
  completed: boolean;
  issues: string[];
}

export interface JobRecord {
  id: string;
  kind: string;
  label: string;
  status: JobStatus;
  created_at: string;
  started_at?: string | null;
  finished_at?: string | null;
  progress: string[];
  result?: Record<string, unknown> | null;
  error?: string | null;
  schedule_id?: string | null;
}

export interface ScheduleEntry {
  id: string;
  workflow_id: string;
  interval_seconds: number;
  label: string;
  enabled: boolean;
  next_run_at?: string | null;
  last_run_at?: string | null;
  runs: number;
}

export interface Diagnosis {
  category: string;
  summary: string;
  likely_cause: string;
  suggested_fix: string;
  confidence: number;
  evidence: string[];
}

export interface MarketplaceEntry {
  id: string;
  name: string;
  description: string;
  version: string;
  source: string;
  installed: boolean;
  tags: string[];
}

export interface PluginInfo {
  name: string;
  version: string;
  description: string;
  path: string;
  loaded: boolean;
  error?: string | null;
}

export interface RemoteStatus {
  enabled: boolean;
  host: string;
  port: number;
  token_required: boolean;
  note: string;
}

export interface AutonomyStatus {
  enabled: boolean;
  specialists: SpecialistInfo[];
  workflows: string[];
  bus_messages: number;
  jobs: number;
  active_jobs: number;
  schedules: number;
  scheduler_running: boolean;
  remote: RemoteStatus;
}

// --- files ----------------------------------------------------------------

export interface FileEntry {
  name: string;
  path: string;
  is_dir: boolean;
  size: number;
  modified: number;
}

export interface FileListing {
  path: string;
  parent: string;
  entries: FileEntry[];
  count: number;
}

export interface FileText {
  path: string;
  text: string;
  truncated: boolean;
  bytes: number;
}
