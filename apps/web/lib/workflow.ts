import type { WorkflowTask } from "@/services/api";

/** Agrupa as tarefas em etapas: cada uma começa quando termina aquilo de que depende. */
export function stages(tasks: WorkflowTask[]): WorkflowTask[][] {
  const level = new Map<string, number>();
  const result: WorkflowTask[][] = [];
  for (const task of tasks) {
    // As dependências sempre apontam para tarefas anteriores da lista.
    const position = Math.max(
      0,
      ...task.depends_on.map((key) => (level.get(key) ?? 0) + 1),
    );
    level.set(task.key, position);
    (result[position] ??= []).push(task);
  }
  return result;
}
