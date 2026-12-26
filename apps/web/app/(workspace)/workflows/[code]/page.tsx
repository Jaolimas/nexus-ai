import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Section } from "@/components/agents/result-view";
import { MissionItems } from "@/components/missions/mission-board";
import { Message, PermissionDenied } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { TeamActivation } from "@/components/workflows/team-activation";
import { WorkflowForm } from "@/components/workflows/workflow-form";
import { stages } from "@/lib/workflow";
import type { WorkflowDetail, WorkflowTask } from "@/services/api";
import { load } from "@/services/server-api";

export const metadata: Metadata = { title: "Workflow" };

export default async function WorkflowPage({
  params,
}: PageProps<"/workflows/[code]">) {
  const { code } = await params;
  if (!/^[a-z-]{3,50}$/.test(code)) notFound();
  const workflow = await load<WorkflowDetail>(`/workflows/${code}`);
  if (!workflow) return <PermissionDenied />;
  return (
    <div className="max-w-4xl">
      <PageHeader
        title={workflow.name}
        back={{ href: "/workflows", label: "Workflows" }}
      >
        <p>{workflow.purpose}</p>
        <p className="mt-2">
          <span className="text-ink">Você recebe:</span> {workflow.deliverable}
        </p>
      </PageHeader>
      <div className="grid grid-cols-1 gap-10">
        {workflow.inactive.length > 0 ? (
          <TeamActivation workflow={workflow} />
        ) : workflow.problem ? (
          <Message title="Ainda não dá para iniciar">
            {workflow.problem}
          </Message>
        ) : (
          <Section title="Dados para começar">
            <WorkflowForm workflow={workflow} />
          </Section>
        )}
        <Plan workflow={workflow} />
        {workflow.runs.length > 0 ? (
          <Section title="Execuções">
            <MissionItems missions={workflow.runs} />
          </Section>
        ) : null}
      </div>
    </div>
  );
}

function Plan({ workflow }: { workflow: WorkflowDetail }) {
  const steps = stages(workflow.tasks);
  return (
    <Section title="Como a equipe trabalha">
      <p className="mb-5 max-w-[70ch] leading-relaxed text-muted">
        Cada entrega passa pela revisão de outro agente. Tarefas da mesma etapa
        acontecem ao mesmo tempo. Versão {workflow.version} do plano.
      </p>
      <ol className="grid gap-6">
        {steps.map((tasks, index) => (
          <li key={index}>
            <h3 className="mb-2 text-[15px] text-muted">Etapa {index + 1}</h3>
            <ul className="divide-y divide-line card">
              {tasks.map((task) => (
                <Step key={task.key} task={task} />
              ))}
            </ul>
          </li>
        ))}
        <li>
          <h3 className="mb-2 text-[15px] text-muted">
            Etapa {steps.length + 1}
          </h3>
          <p className="card px-5 py-4">
            <span className="font-medium">Relatório final</span>
            <AgentLink {...workflow.reporter} />
          </p>
        </li>
      </ol>
    </Section>
  );
}

function AgentLink({ code, name }: { code: string; name: string }) {
  return (
    <span className="mt-1 block text-[15px] text-muted">
      <Link
        href={`/employees/${code}`}
        className="text-accent underline-offset-4 hover:underline"
      >
        {name}
      </Link>
    </span>
  );
}

function Step({ task }: { task: WorkflowTask }) {
  return (
    <li className="px-5 py-4">
      <h4 className="font-medium">
        {task.key}. {task.title}
        {task.required ? null : (
          <span className="font-normal text-muted"> (opcional)</span>
        )}
      </h4>
      <AgentLink {...task.agent} />
      <details className="mt-2">
        <summary className="cursor-pointer text-[15px] text-muted">
          Pedido e critérios
        </summary>
        <p className="mt-2 max-w-[75ch] leading-relaxed">{task.objective}</p>
        <ol className="mt-3 max-w-[75ch] list-decimal pl-5 leading-relaxed text-muted">
          {task.criteria.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ol>
      </details>
    </li>
  );
}
