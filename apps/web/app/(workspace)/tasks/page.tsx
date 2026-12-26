import type { Metadata } from "next";
import { TaskBoard } from "@/components/agents/task-board";
import { PageHeader } from "@/components/ui/page-header";

export const metadata: Metadata = { title: "Tarefas" };

export default function TasksPage() {
  return (
    <div className="max-w-4xl">
      <PageHeader title="Tarefas">
        As 50 tarefas mais recentes que você deu aos agentes.
      </PageHeader>
      <TaskBoard />
    </div>
  );
}
