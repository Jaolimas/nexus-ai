import type { AgentSummary } from "@/services/api";

/** Quadro mostrado antes do login, quando a API ainda não pode ser consultada. */
export const publicRoster = [
  { name: "Executivo", seats: 4 },
  { name: "Inteligência", seats: 5 },
  { name: "Marketing", seats: 6 },
  { name: "Vendas", seats: 6 },
  { name: "Financeiro", seats: 5 },
  { name: "Operações", seats: 5 },
  { name: "RH", seats: 4 },
  { name: "Jurídico", seats: 3 },
  { name: "Tecnologia", seats: 5 },
  { name: "Auditoria", seats: 4 },
] as const;

export type TreeNode = { agent: AgentSummary; reports: TreeNode[] };

/** Monta a hierarquia a partir da lista plana; o topo é quem não tem superior. */
export function buildTree(agents: AgentSummary[]): TreeNode[] {
  const byManager = new Map<string | null, AgentSummary[]>();
  for (const agent of agents) {
    const manager = agent.manager?.code ?? null;
    byManager.set(manager, [...(byManager.get(manager) ?? []), agent]);
  }
  const branch = (manager: string | null): TreeNode[] =>
    (byManager.get(manager) ?? []).map((agent) => ({
      agent,
      reports: branch(agent.code),
    }));
  return branch(null);
}

export const teamSize = (node: TreeNode): number =>
  node.reports.reduce((total, report) => total + 1 + teamSize(report), 0);
