export type CurrentUser = {
  id: string;
  email: string;
  display_name: string;
  organization_name: string;
  roles: string[];
  permissions: string[];
  mfa_setup_required: boolean;
  demo: boolean;
};

export type MfaState = {
  enabled_at: string | null;
  recovery_codes_left: number;
  mandatory: boolean;
};

export type MfaSetup = { secret: string; uri: string; qr: string[] };

export type SystemComponent = {
  id: string;
  status: "ok" | "down";
  latency_ms: number | null;
  detail: string;
};

export type SystemStatus = {
  environment: string;
  version: string;
  checked_at: string;
  components: SystemComponent[];
};

export type AuditEntry = {
  id: string;
  actor_type: "user" | "agent" | "system";
  event_type: string;
  entity_type: string | null;
  entity_id: string | null;
  details: Record<string, unknown>;
  created_at: string;
  actor_name: string | null;
};

export type AuditPage = { items: AuditEntry[]; next_cursor: string | null };

export type AgentStatus = "planned" | "active" | "paused";
export type AgentRole = "executive" | "lead" | "specialist";

export type AgentRef = {
  code: string;
  name: string;
  role: AgentRole;
  status: AgentStatus;
};

export type Department = {
  code: string;
  name: string;
  description: string;
  lead: AgentRef | null;
  agents: AgentRef[];
};

export type AgentSummary = AgentRef & {
  id: string;
  mission: string;
  department: { code: string; name: string };
  manager: AgentRef | null;
};

export type AgentDetail = AgentSummary & { reports: AgentRef[] };
export type AgentPage = { items: AgentSummary[]; total: number };

/** `null` em uma seção significa que o papel da pessoa não permite vê-la. */
export type Dashboard = {
  generated_at: string;
  departments: Department[];
  missions: MissionSummary[] | null;
  pending_approvals: number | null;
  components: SystemComponent[] | null;
  recent_activity: AuditEntry[] | null;
};

export type AgentWorkspace = {
  ai_problem: string | null;
  capabilities: {
    version: number;
    purpose: string;
    responsibilities: string[];
    restrictions: string[];
    success_criteria: string[];
    tools: {
      name: string;
      label: string;
      description: string;
      /** Falso quando depende de uma fonte externa desligada ou sem chave. */
      available: boolean;
    }[];
    skills: {
      code: string;
      name: string;
      description: string;
      enabled: boolean;
    }[];
    model: string;
    timeout_seconds: number;
    max_cost_usd: string;
    max_tool_calls: number;
    max_delegated_tasks: number;
  } | null;
};

export type Risk = "low" | "medium" | "high" | "critical";

export type ApprovalStatus =
  | "pending"
  | "executing"
  | "executed"
  | "failed"
  | "uncertain"
  | "rejected"
  | "expired"
  | "invalidated"
  | "superseded"
  | "cancelled"
  | "blocked";

export type Approval = {
  id: string;
  agent: AgentRef;
  run_id: string;
  mission_id: string | null;
  action_type: string;
  action_label: string;
  description: string;
  reason: string;
  destination: string;
  subject: string;
  content: string;
  /** Verdadeiro quando o texto veio cortado; `api.approval` traz o completo. */
  content_clipped: boolean;
  route: string;
  /** Devolvido na decisão: ela só vale para o que estava na tela. */
  payload_hash: string;
  risk: Risk;
  risk_reasons: string[];
  consequence: string;
  status: ApprovalStatus;
  revised: boolean;
  created_at: string;
  expires_at: string;
  decided_by: string | null;
  decided_at: string | null;
  comment: string | null;
  outcome: string | null;
};

export type ApprovalPolicy = {
  action_type: string;
  label: string;
  enabled: boolean;
  /** O que falta configurar no .env, ou `null`. */
  problem: string | null;
  route: string;
  max_content: number;
};

export type ApprovalCenter = {
  pending: Approval[];
  history: Approval[];
  policies: ApprovalPolicy[];
  always_blocked: string[];
};

export type RunStatus =
  "running" | "completed" | "needs_review" | "blocked" | "failed" | "cancelled";

export type RunSummary = {
  id: string;
  agent: AgentRef;
  objective: string;
  status: RunStatus;
  error_message: string | null;
  created_at: string;
  finished_at: string | null;
  delegated: boolean;
  /** `null` nas tarefas delegadas: o custo aparece na tarefa principal. */
  estimated_cost_usd: string | null;
};

export type RunResult = {
  summary: string;
  structured_result: {
    findings: {
      statement: string;
      kind: "fact" | "inference" | "hypothesis";
      sources: string[];
    }[];
    recommendations: {
      action: string;
      rationale: string;
      priority: "high" | "medium" | "low";
      owner_code: string | null;
    }[];
  };
  proposed_actions: {
    /** Ausente nas entregas anteriores à Central de Aprovações. */
    type?: string;
    description: string;
    risk: Risk;
    reason: string;
  }[];
  confidence: number;
  limitations: string[];
};

export type RunStep = {
  position: number;
  tool: string;
  label: string;
  /** Só existe quando a consulta usou uma skill. */
  skill_version: number | null;
  arguments: unknown;
  result: unknown;
  status: "ok" | "error" | "denied";
  child_run_id: string | null;
  duration_ms: number;
};

export type RunDetail = RunSummary & {
  parent_run_id: string | null;
  mission_id: string | null;
  purpose: "direct" | "plan" | "plan_review" | "task" | "review" | "report";
  /** Nas etapas de coordenação de uma missão só há o resumo. */
  result: RunResult | { summary: string } | null;
  model: string;
  definition_version: number;
  confidential: boolean;
  /** `content` é `null` quando a memória foi apagada depois. */
  memories: { ref: string; content: string | null }[];
  cancel_requested: boolean;
  approvals: Approval[];
  steps: RunStep[];
};

export type MissionStatus =
  | "planning"
  | "awaiting_approval"
  | "awaiting_actions"
  | "running"
  | "interrupted"
  | "completed"
  | "partial"
  | "failed"
  | "cancelled";

export type MissionTaskStatus =
  | "pending"
  | "running"
  | "in_review"
  | "completed"
  | "failed"
  | "skipped"
  | "cancelled";

export type WorkflowRef = { code: string; name: string; version: number };

export type MissionSummary = {
  id: string;
  title: string;
  /** Nulo quando o plano é do CEO desde o começo. */
  workflow: WorkflowRef | null;
  status: MissionStatus;
  created_at: string;
  finished_at: string | null;
  estimated_cost_usd: string;
};

export type MissionList = {
  problem: string | null;
  default_budget_usd: string;
  items: MissionSummary[];
};

export type MissionDelivery = {
  run_id: string;
  version: number;
  status: RunStatus;
  summary: string | null;
  error_message: string | null;
  review: {
    run_id: string;
    reviewer: AgentRef;
    approved: boolean;
    summary: string;
    criteria: { number: number; met: boolean; note: string }[];
  } | null;
};

export type MissionTask = {
  key: string;
  title: string;
  description: string;
  agent: AgentRef;
  depends_on: string[];
  acceptance_criteria: string[];
  required: boolean;
  status: MissionTaskStatus;
  error_message: string | null;
  deliveries: MissionDelivery[];
};

export type MissionDetail = MissionSummary & {
  objective: string;
  message: string | null;
  budget_usd: string;
  confidential: boolean;
  cancel_requested: boolean;
  plan_version: number;
  plan_summary: string | null;
  plan_limitations: string[];
  plan_review: { approved: boolean; summary: string; changes: string[] } | null;
  tasks: MissionTask[];
  report: RunResult | null;
  report_run_id: string | null;
  actions: Approval[];
  events: { id: number; kind: string; message: string; created_at: string }[];
};

export type WorkflowSummary = {
  code: string;
  version: number;
  name: string;
  purpose: string;
  deliverable: string;
  tasks: number;
  team: number;
  inactive: number;
  runs: number;
};

export type WorkflowInput = {
  id: string;
  label: string;
  hint: string;
  example: string | null;
  required: boolean;
  long: boolean;
};

export type WorkflowTask = {
  key: string;
  title: string;
  objective: string;
  agent: AgentRef;
  depends_on: string[];
  criteria: string[];
  required: boolean;
};

export type WorkflowDetail = {
  code: string;
  version: number;
  name: string;
  purpose: string;
  deliverable: string;
  notice: string | null;
  inputs: WorkflowInput[];
  tasks: WorkflowTask[];
  reporter: AgentRef;
  inactive: AgentRef[];
  can_activate: boolean;
  problem: string | null;
  default_budget_usd: string;
  runs: MissionSummary[];
};

export type ReportSummary = {
  mission_id: string;
  title: string;
  status: MissionStatus;
  workflow: WorkflowRef | null;
  author: AgentRef;
  finished_at: string | null;
  summary: string;
  evidence: { fact: number; inference: number; hypothesis: number };
  confidential: boolean;
};

export type ReportList = { items: ReportSummary[]; hidden: number };

export type ReportDetail = ReportSummary & {
  objective: string;
  message: string | null;
  result: RunResult;
  run_id: string;
  tasks: {
    key: string;
    title: string;
    agent: AgentRef;
    status: MissionTaskStatus;
    run_id: string | null;
  }[];
};

export type SkillCategory =
  | "data"
  | "finance"
  | "operations"
  | "sales"
  | "marketing"
  | "governance"
  | "communication"
  | "technology";

export type SkillSummary = {
  code: string;
  name: string;
  category: SkillCategory;
  description: string;
  version: number;
  agents: AgentRef[];
  uses: number;
  failures: number;
  last_used_at: string | null;
};

export type SkillDetail = Omit<SkillSummary, "agents"> & {
  owner: AgentRef | null;
  documentation: string;
  instructions: string;
  permissions: string[];
  checks_numbers: boolean;
  input_schema: unknown;
  output_schema: unknown;
  example: { arguments: unknown; texts: { pedido: string } };
  tests: string[];
  agents: (AgentRef & { skill_enabled: boolean })[];
  versions: { version: number; fingerprint: string; registered_at: string }[];
};

/** O resultado varia com a skill; os avisos existem em todas. */
export type SkillResult = {
  version: number;
  result: { notes: string[] } & Record<string, unknown>;
  unverified?: { numbers: number[]; from_premises: string[]; note: string };
};

export type Usage = {
  days: number;
  model: string;
  ai_problem: string | null;
  spent_24h_usd: string;
  budget_24h_usd: string;
  by_agent: {
    code: string;
    name: string;
    calls: number;
    input_tokens: number;
    output_tokens: number;
    estimated_cost_usd: string;
  }[];
  by_day: { day: string; estimated_cost_usd: string }[];
  by_stage: {
    stage: string;
    runs: number;
    calls: number;
    median_latency_ms: number;
    estimated_cost_usd: string;
  }[];
  top_missions: { id: string; title: string; estimated_cost_usd: string }[];
};

/** `total` zero: ainda não há o que medir. */
export type Share = { part: number; total: number };

export type AgentPerformance = {
  code: string;
  name: string;
  tasks: number;
  completed: number;
  median_seconds: number | null;
  tool_calls: number;
  tool_ok: number;
  findings: number;
  sourced: number;
  cost: string;
};

export type Performance = {
  days: number;
  overview: {
    task_completion: Share;
    mission_completion: Share;
    tool_success: Share;
    evidence_coverage: Share;
    approval_compliance: Share;
    human_override: Share;
    model_failures: Share;
    median_task_seconds: number | null;
    median_model_ms: number | null;
    average_mission_cost: string | null;
  };
  by_agent: AgentPerformance[];
};

export type TraceSpan = {
  id: string;
  parent_id: string | null;
  kind: "mission" | "agent" | "model" | "tool" | "approval";
  name: string;
  status: string;
  started_at: string;
  ended_at: string | null;
  agent: string | null;
  detail: string | null;
  model: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  cost: string | null;
};

export type Trace = {
  id: string;
  correlation_id: string | null;
  spans: TraceSpan[];
};

export type Classification = "internal" | "confidential" | "restricted";

export type DocumentItem = {
  id: string;
  title: string;
  source: string;
  file_name: string;
  media_type: string;
  classification: Classification;
  departments: string[];
  masked: number;
  uploaded_by: string;
  created_at: string;
  expires_at: string | null;
};

export type Library = {
  can_manage: boolean;
  model: { name: string; available: boolean; pending: number };
  documents: (DocumentItem & { chunks: number; indexed: number })[];
};

export type Passage = {
  position: number;
  page: number | null;
  section: string | null;
  content: string;
};

export type DocumentDetail = DocumentItem & { passages: Passage[] };

export type SearchHit = {
  document_id: string;
  title: string;
  source: string;
  classification: Classification;
  passage: Passage;
};

export type DocumentFields = Pick<
  DocumentItem,
  "title" | "source" | "classification" | "departments" | "expires_at"
>;

export type MemoryScope = "agent" | "department" | "company";
export type MemoryKind = "preference" | "learning" | "decision" | "fact";

export type Memory = {
  id: string;
  scope: MemoryScope;
  agent: AgentRef | null;
  department: string | null;
  kind: MemoryKind;
  status: "proposed" | "active";
  content: string;
  reason: string;
  /** `null` quando uma pessoa escreveu a memória diretamente. */
  proposed_by: AgentRef | null;
  run_id: string | null;
  mission_id: string | null;
  corrected: boolean;
  decided_by: string | null;
  decided_at: string | null;
  created_at: string;
  expires_at: string | null;
};

export type MemoryCenter = { can_manage: boolean; items: Memory[] };

export type MemoryFields = Pick<
  Memory,
  "content" | "kind" | "scope" | "reason" | "expires_at"
> & { target: string | null };

export type IntegrationState =
  "ok" | "failing" | "unused" | "disabled" | "not_configured";

export type Integration = {
  id: string;
  name: string;
  provides: string;
  state: IntegrationState;
  enabled: boolean;
  configured: boolean;
  /** Nome da variável no .env. A chave nunca chega ao navegador. */
  key_variable: string | null;
  /** O que a variável guarda, como "uma chave" ou "um e-mail de contato". */
  key_label: string;
  cache_seconds: number;
  limits: { calls: number; window_seconds: number; used: number }[];
  attribution: string;
  terms: string;
  terms_url: string;
  last_success_at: string | null;
  last_failure_at: string | null;
  last_error: string | null;
  network_calls_30d: number;
  cached_calls_30d: number;
  agents: AgentRef[];
};

export type IntegrationReading = {
  record_id: string;
  name: string;
  url: string;
  attribution: string;
  fetched_at: string;
  published_at: string | null;
  warnings: string[];
  data: unknown;
};

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly code: string | null = null,
  ) {
    super(message);
  }
}

const OFFLINE =
  "Sem contato com o servidor. Confira se a NEXUS está em execução.";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, init);
  } catch (error) {
    if (init?.signal?.aborted) throw error;
    throw new ApiError(0, OFFLINE);
  }
  if (response.status === 204) return undefined as T;
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const error = (
      body as { error?: { code?: string; message?: string } } | null
    )?.error;
    throw new ApiError(
      response.status,
      error?.message ?? OFFLINE,
      error?.code ?? null,
    );
  }
  return body as T;
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  login: (email: string, password: string, code?: string) =>
    request<CurrentUser>(
      "/auth/login",
      json("POST", { email, password, ...(code ? { code } : {}) }),
    ),
  openDemo: () => request<CurrentUser>("/auth/demo", { method: "POST" }),
  startMfa: (password: string) =>
    request<MfaSetup>("/auth/mfa/setup", json("POST", { password })),
  confirmMfa: (code: string) =>
    request<{ recovery_codes: string[] }>(
      "/auth/mfa/confirm",
      json("POST", { code }),
    ),
  renewRecoveryCodes: (password: string, code: string) =>
    request<{ recovery_codes: string[] }>(
      "/auth/mfa/recovery-codes",
      json("POST", { password, code }),
    ),
  disableMfa: (password: string, code: string) =>
    request<void>("/auth/mfa/disable", json("POST", { password, code })),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  systemStatus: (signal: AbortSignal) =>
    request<SystemStatus>("/system/status", { signal }),
  setAgentStatus: (code: string, status: "active" | "paused") =>
    request<AgentRef>(`/agents/${code}/status`, json("PUT", { status })),
  setAgentSkill: (code: string, skill: string, enabled: boolean) =>
    request<{ enabled: boolean }>(
      `/agents/${code}/skills/${skill}`,
      json("PUT", { enabled }),
    ),
  trySkill: (code: string, args: unknown, text: string) =>
    request<SkillResult>(
      `/skills/${code}/try`,
      json("POST", { arguments: args, text }),
    ),
  setIntegration: (id: string, enabled: boolean) =>
    request<{ enabled: boolean }>(
      `/integrations/${id}`,
      json("PUT", { enabled }),
    ),
  checkIntegration: (id: string) =>
    request<IntegrationReading>(`/integrations/${id}/check`, {
      method: "POST",
    }),
  startRun: (code: string, objective: string) =>
    request<{ id: string }>(
      `/agents/${code}/runs`,
      json("POST", { objective }),
    ),
  runs: (signal: AbortSignal) =>
    request<RunSummary[]>("/agent-runs", { signal }),
  run: (id: string, signal: AbortSignal) =>
    request<RunDetail>(`/agent-runs/${id}`, { signal }),
  cancelRun: (id: string) =>
    request<null>(`/agent-runs/${id}/cancel`, { method: "POST" }),
  missions: (signal: AbortSignal) =>
    request<MissionList>("/missions", { signal }),
  mission: (id: string, signal: AbortSignal) =>
    request<MissionDetail>(`/missions/${id}`, { signal }),
  createMission: (objective: string, budget_usd: string) =>
    request<{ id: string }>(
      "/missions",
      json("POST", { objective, budget_usd }),
    ),
  startWorkflow: (
    code: string,
    answers: Record<string, string>,
    budget_usd: string,
  ) =>
    request<{ id: string }>(
      `/workflows/${code}/runs`,
      json("POST", { answers, budget_usd }),
    ),
  activateTeam: (code: string) =>
    request<null>(`/workflows/${code}/team`, { method: "POST" }),
  decidePlan: (
    id: string,
    plan_version: number,
    action: "approve" | "change" | "reject",
    comment = "",
  ) =>
    request<null>(
      `/missions/${id}/plan-decision`,
      json("POST", { action, plan_version, comment }),
    ),
  resumeMission: (id: string, budget_usd: string) =>
    request<null>(`/missions/${id}/resume`, json("POST", { budget_usd })),
  cancelMission: (id: string) =>
    request<null>(`/missions/${id}/cancel`, { method: "POST" }),
  approvals: (signal: AbortSignal) =>
    request<ApprovalCenter>("/approvals", { signal }),
  approvalCount: (signal: AbortSignal) =>
    request<{ pending: number }>("/approvals/count", { signal }),
  approval: (id: string) => request<Approval>(`/approvals/${id}`),
  approve: (item: Approval, comment: string, accept_high_risk: boolean) =>
    request<Approval>(
      `/approvals/${item.id}/approve`,
      json("POST", {
        payload_hash: item.payload_hash,
        comment,
        accept_high_risk,
      }),
    ),
  reject: (item: Approval, comment: string) =>
    request<Approval>(
      `/approvals/${item.id}/reject`,
      json("POST", { payload_hash: item.payload_hash, comment }),
    ),
  revise: (
    id: string,
    changes: Pick<Approval, "destination" | "subject" | "content">,
  ) => request<Approval>(`/approvals/${id}/revise`, json("POST", changes)),
  setApprovalPolicy: (type: string, enabled: boolean) =>
    request<{ enabled: boolean }>(
      `/approvals/policies/${type}`,
      json("PUT", { enabled }),
    ),
  trace: (path: string, signal: AbortSignal) =>
    request<Trace>(path, { signal }),
  documents: (signal: AbortSignal) =>
    request<Library>("/documents", { signal }),
  addDocument: (form: FormData) =>
    request<{ id: string; masked: number }>("/documents", {
      method: "POST",
      body: form,
    }),
  updateDocument: (id: string, fields: DocumentFields) =>
    request<void>(`/documents/${id}`, json("PUT", fields)),
  deleteDocument: (id: string) =>
    request<void>(`/documents/${id}`, { method: "DELETE" }),
  searchDocuments: (query: string) =>
    request<SearchHit[]>("/documents/search", json("POST", { query })),
  memories: (signal: AbortSignal) =>
    request<MemoryCenter>("/memories", { signal }),
  addMemory: (fields: MemoryFields) =>
    request<{ id: string }>("/memories", json("POST", fields)),
  correctMemory: (id: string, fields: MemoryFields) =>
    request<{ id: string }>(`/memories/${id}`, json("PUT", fields)),
  decideMemory: (id: string, approve: boolean) =>
    request<void>(`/memories/${id}/decision`, json("POST", { approve })),
  deleteMemory: (id: string) =>
    request<void>(`/memories/${id}`, { method: "DELETE" }),
  dashboard: (signal: AbortSignal) =>
    request<Dashboard>("/dashboard", { signal }),
};
