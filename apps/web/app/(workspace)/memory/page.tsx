import type { Metadata } from "next";
import { MemoryBoard } from "@/components/knowledge/memory-board";
import { PageHeader } from "@/components/ui/page-header";
import type { AgentPage, Department } from "@/services/api";
import { load } from "@/services/server-api";

export const metadata: Metadata = { title: "Memória" };

export default async function MemoryPage() {
  const [departments, agents] = await Promise.all([
    load<Department[]>("/departments"),
    load<AgentPage>("/agents?status=active"),
  ]);
  return (
    <div className="max-w-4xl">
      <PageHeader title="Memória">
        O que os agentes lembram de uma tarefa para outra. Eles podem sugerir,
        mas nada vale antes da sua aprovação.
      </PageHeader>
      <MemoryBoard
        departments={departments ?? []}
        agents={agents?.items ?? []}
      />
    </div>
  );
}
