import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { RunReport } from "@/components/agents/run-report";
import { PageHeader } from "@/components/ui/page-header";

export const metadata: Metadata = { title: "Tarefa" };

export default async function TaskPage({ params }: PageProps<"/tasks/[id]">) {
  const { id } = await params;
  if (!/^[0-9a-f-]{36}$/i.test(id)) notFound();
  return (
    <div className="max-w-4xl">
      <PageHeader title="Tarefa" back={{ href: "/tasks", label: "Tarefas" }} />
      <RunReport id={id} />
    </div>
  );
}
