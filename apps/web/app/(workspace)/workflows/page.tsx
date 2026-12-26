import type { Metadata } from "next";
import Link from "next/link";
import { PermissionDenied } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { count } from "@/lib/format";
import type { WorkflowSummary } from "@/services/api";
import { load } from "@/services/server-api";

export const metadata: Metadata = { title: "Workflows" };

export default async function WorkflowsPage() {
  const workflows = await load<WorkflowSummary[]>("/workflows");
  if (!workflows) return <PermissionDenied />;
  return (
    <>
      <PageHeader title="Workflows">
        Trabalhos com o plano já pronto. Você responde a poucas perguntas,
        aprova o plano e recebe um relatório.
      </PageHeader>
      <ul className="divide-y divide-line card">
        {workflows.map((item) => (
          <li
            key={item.code}
            className="relative grid gap-x-8 gap-y-2 px-5 py-5 transition-colors hover:bg-fill sm:px-6 md:grid-cols-[minmax(0,1fr)_11rem_9rem]"
          >
            <div>
              <h2>
                <Link
                  href={`/workflows/${item.code}`}
                  className="text-xl font-semibold tracking-tight after:absolute after:inset-0"
                >
                  {item.name}
                </Link>
              </h2>
              <p className="mt-0.5 max-w-[65ch] text-[15px] leading-relaxed text-muted">
                {item.purpose}
              </p>
            </div>
            <p className="text-[15px]">
              {count(item.tasks, "tarefa", "tarefas")}
              <span className="block text-muted">
                {item.inactive === 0
                  ? "Equipe pronta"
                  : `${item.inactive} de ${item.team} cargos por ativar`}
              </span>
            </p>
            <p className="text-[15px]">
              <span className="text-muted md:block">Já usado </span>
              {item.runs === 0 ? "Nunca" : count(item.runs, "vez", "vezes")}
            </p>
          </li>
        ))}
      </ul>
    </>
  );
}
