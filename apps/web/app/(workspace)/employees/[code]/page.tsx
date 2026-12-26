import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import { StatusButton, TaskForm } from "@/components/agents/agent-controls";
import { AgentSkills } from "@/components/skills/agent-skills";
import { Capabilities } from "@/components/agents/capabilities";
import { RunList } from "@/components/agents/run-list";
import { AgentList } from "@/components/organization/agent-list";
import { AgentStatusLabel } from "@/components/organization/agent-status";
import { Notice, PermissionDenied } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { AgentNumbers } from "@/components/performance";
import { memoryKindNames, roleNames } from "@/lib/format";
import type {
  AgentDetail,
  AgentPerformance,
  AgentWorkspace,
  MemoryCenter,
  RunSummary,
} from "@/services/api";
import { load, readSession } from "@/services/server-api";

export async function generateMetadata({
  params,
}: PageProps<"/employees/[code]">): Promise<Metadata> {
  return { title: decodeURIComponent((await params).code).toUpperCase() };
}

const link = "text-accent underline-offset-4 hover:underline";

function Fact({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-sm text-muted">{term}</dt>
      <dd className="mt-1">{children}</dd>
    </div>
  );
}

export default async function EmployeePage({
  params,
}: PageProps<"/employees/[code]">) {
  const { code } = await params;
  const [agent, workspace, runs, session, numbers, memory] = await Promise.all([
    load<AgentDetail>(`/agents/${code}`),
    load<AgentWorkspace>(`/agents/${code}/workspace`),
    load<RunSummary[]>(`/agent-runs?agent=${code}&limit=5`),
    readSession(),
    load<AgentPerformance>(`/analytics/performance/${code}?days=30`),
    load<MemoryCenter>(`/memories?agent=${code}`),
  ]);
  if (!agent || !workspace) return <PermissionDenied />;
  const { capabilities, ai_problem: problem } = workspace;
  const permissions =
    session.state === "authenticated" ? session.user.permissions : [];
  const canManage = permissions.includes("agents.manage");
  const active = agent.status === "active";
  return (
    <div className="max-w-4xl">
      <PageHeader
        title={agent.name}
        back={{ href: "/employees", label: "Funcionários" }}
      >
        {agent.mission}
      </PageHeader>
      <dl className="grid gap-x-8 gap-y-5 card px-6 py-5 sm:grid-cols-3">
        <Fact term="Código">{agent.code}</Fact>
        <Fact term="Situação">
          <AgentStatusLabel status={agent.status} />
        </Fact>
        <Fact term="Nível">{roleNames[agent.role]}</Fact>
        <Fact term="Departamento">
          <Link href={`/departments/${agent.department.code}`} className={link}>
            {agent.department.name}
          </Link>
        </Fact>
        <Fact term="Superior">
          {agent.manager ? (
            <Link href={`/employees/${agent.manager.code}`} className={link}>
              {agent.manager.name}
            </Link>
          ) : (
            "Topo da hierarquia"
          )}
        </Fact>
      </dl>
      {capabilities ? (
        <div className="mt-8 grid grid-cols-1 gap-8">
          {problem ? <Notice>{problem}</Notice> : null}
          {active && !problem && permissions.includes("agents.run") ? (
            <TaskForm code={agent.code} name={agent.name} />
          ) : null}
          {!active && !problem ? (
            <p className="max-w-[65ch] leading-relaxed text-muted">
              As instruções, ferramentas e limites deste agente já estão
              definidos. Ele só trabalha depois de ativado, e só usa IA quando
              recebe uma tarefa.
            </p>
          ) : null}
          {canManage && (active || !problem) ? (
            <StatusButton code={agent.code} status={agent.status} />
          ) : null}
        </div>
      ) : (
        <p className="mt-6 max-w-[65ch] leading-relaxed text-muted">
          Este cargo está previsto e ainda não trabalha. Instruções, ferramentas
          e limites serão definidos e testados antes da ativação.
        </p>
      )}
      {runs && runs.length > 0 ? (
        <section className="mt-12">
          <h2 className="mb-4 text-xl font-semibold tracking-tight">
            Tarefas recentes
          </h2>
          <RunList runs={runs} />
        </section>
      ) : null}
      {numbers && numbers.tasks > 0 ? (
        <section className="mt-12">
          <h2 className="mb-4 text-xl font-semibold tracking-tight">
            Últimos 30 dias
          </h2>
          <AgentNumbers agent={numbers} />
        </section>
      ) : null}
      {memory && memory.items.length > 0 ? (
        <section className="mt-12">
          <h2 className="mb-4 text-xl font-semibold tracking-tight">
            Memória própria e sugestões
          </h2>
          <ul className="grid max-w-[75ch] gap-4">
            {memory.items.map((item) => (
              <li key={item.id} className="leading-relaxed">
                {item.content}
                <span className="block text-sm text-muted">
                  {memoryKindNames[item.kind]}
                  {item.status === "proposed" ? ", espera validação" : null}
                </span>
              </li>
            ))}
          </ul>
          <Link href="/memory" className={`mt-4 inline-block ${link}`}>
            Abrir a memória
          </Link>
        </section>
      ) : null}
      {capabilities ? <Capabilities capabilities={capabilities} /> : null}
      {capabilities && capabilities.skills.length > 0 ? (
        <AgentSkills
          code={agent.code}
          skills={capabilities.skills}
          canManage={canManage}
        />
      ) : null}
      {agent.reports.length > 0 ? (
        <section className="mt-12">
          <h2 className="mb-4 text-xl font-semibold tracking-tight">
            Equipe direta
          </h2>
          <AgentList agents={agent.reports} />
        </section>
      ) : null}
    </div>
  );
}
