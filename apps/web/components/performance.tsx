import type { ReactNode } from "react";
import { count, elapsed, money } from "@/lib/format";
import type { AgentPerformance, Share } from "@/services/api";

/** Porcentagem sempre acompanhada dos dois números que a formam. */
export function ShareValue({ share, unit }: { share: Share; unit: string }) {
  if (share.total === 0)
    return <span className="text-muted">Ainda sem dados</span>;
  return (
    <>
      <span className="text-xl font-semibold tracking-tight tabular-nums">
        {Math.floor((share.part / share.total) * 100)}%
      </span>
      <span className="block text-sm text-muted">
        {share.part} de {share.total} {unit}
      </span>
    </>
  );
}

export function Figure({
  term,
  children,
}: {
  term: string;
  children: ReactNode;
}) {
  return (
    <div>
      <dt className="text-[15px] text-muted">{term}</dt>
      <dd className="mt-1">{children}</dd>
    </div>
  );
}

export function Plain({ children }: { children: ReactNode }) {
  return (
    <span className="text-xl font-semibold tracking-tight tabular-nums">
      {children}
    </span>
  );
}

export function AgentNumbers({ agent }: { agent: AgentPerformance }) {
  return (
    <dl className="grid gap-x-8 gap-y-5 card px-6 py-5 sm:grid-cols-3">
      <Figure term="Tarefas concluídas">
        <ShareValue
          share={{ part: agent.completed, total: agent.tasks }}
          unit="encerradas"
        />
      </Figure>
      <Figure term="Achados com fonte">
        <ShareValue
          share={{ part: agent.sourced, total: agent.findings }}
          unit="achados"
        />
      </Figure>
      <Figure term="Consultas que funcionaram">
        <ShareValue
          share={{ part: agent.tool_ok, total: agent.tool_calls }}
          unit="consultas"
        />
      </Figure>
      <Figure term="Tempo típico por tarefa">
        {agent.median_seconds === null ? (
          <span className="text-muted">Ainda sem dados</span>
        ) : (
          <Plain>{elapsed(agent.median_seconds)}</Plain>
        )}
      </Figure>
      <Figure term="Custo no período">
        <Plain>{money(agent.cost)}</Plain>
        <span className="block text-sm text-muted">
          {count(agent.tasks, "tarefa", "tarefas")} e outras etapas
        </span>
      </Figure>
    </dl>
  );
}
