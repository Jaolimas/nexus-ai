import type {
  AgentRole,
  AgentStatus,
  ApprovalStatus,
  Classification,
  MemoryKind,
  MissionStatus,
  MissionTaskStatus,
  Risk,
  RunStatus,
  SkillCategory,
} from "@/services/api";

export const time = new Intl.DateTimeFormat("pt-BR", { timeStyle: "medium" });
export const dateTime = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "short",
});
export const decimal = new Intl.NumberFormat("pt-BR", {
  maximumFractionDigits: 1,
});

export const count = (value: number, one: string, many: string) =>
  `${value} ${value === 1 ? one : many}`;

const dollars = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
});

/** Os valores chegam como texto para não perder precisão no caminho. */
export const money = (value: string) => dollars.format(Number(value));

export const duration = (start: string, end: string) =>
  elapsed(Math.max(Date.parse(end) - Date.parse(start), 0) / 1000);

export function elapsed(value: number) {
  if (value > 0 && value < 1) return "menos de 1 s";
  const seconds = Math.round(value);
  return seconds < 60
    ? `${seconds} s`
    : `${Math.floor(seconds / 60)} min ${seconds % 60} s`;
}

export const runStatusNames: Record<RunStatus, string> = {
  running: "Em andamento",
  completed: "Concluída",
  needs_review: "Precisa da sua decisão",
  blocked: "Bloqueada",
  failed: "Falhou",
  cancelled: "Cancelada",
};

export const missionStatusNames: Record<MissionStatus, string> = {
  planning: "Em planejamento",
  awaiting_approval: "Espera a sua decisão",
  awaiting_actions: "Espera a sua aprovação",
  running: "Em andamento",
  interrupted: "Interrompida",
  completed: "Concluída",
  partial: "Concluída em parte",
  failed: "Falhou",
  cancelled: "Cancelada",
};

export const taskStatusNames: Record<MissionTaskStatus, string> = {
  pending: "Na fila",
  running: "Em andamento",
  in_review: "Em revisão",
  completed: "Aprovada",
  failed: "Falhou",
  skipped: "Não será feita",
  cancelled: "Cancelada",
};

export const approvalStatusNames: Record<ApprovalStatus, string> = {
  pending: "Espera a sua decisão",
  executing: "Em execução",
  executed: "Executada",
  failed: "Falhou, sem efeito",
  uncertain: "Sem confirmação",
  rejected: "Recusada",
  expired: "Venceu",
  invalidated: "Invalidada",
  superseded: "Substituída",
  cancelled: "Cancelada com a missão",
  blocked: "Bloqueada",
};

export const riskNames: Record<Risk, string> = {
  low: "Risco baixo",
  medium: "Risco médio",
  high: "Risco alto",
  critical: "Risco crítico",
};

export const statusNames: Record<AgentStatus, string> = {
  active: "Ativo",
  paused: "Pausado",
  planned: "Previsto",
};

export const roleNames: Record<AgentRole, string> = {
  executive: "Diretoria executiva",
  lead: "Liderança",
  specialist: "Especialista",
};

/** Na ordem em que a biblioteca as mostra. */
export const skillCategoryNames: Record<SkillCategory, string> = {
  finance: "Finanças",
  data: "Dados",
  operations: "Operações",
  sales: "Vendas",
  marketing: "Marketing",
  governance: "Governança",
  communication: "Comunicação",
  technology: "Tecnologia",
};

export const classificationNames: Record<Classification, string> = {
  internal: "Interno",
  confidential: "Confidencial",
  restricted: "Restrito",
};

export const memoryKindNames: Record<MemoryKind, string> = {
  preference: "Preferência",
  decision: "Decisão",
  fact: "Fato",
  learning: "Aprendizado",
};
