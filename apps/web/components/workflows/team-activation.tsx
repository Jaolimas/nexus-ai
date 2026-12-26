"use client";

import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { useAction } from "@/hooks/use-action";
import { count } from "@/lib/format";
import { api, type WorkflowDetail } from "@/services/api";

export function TeamActivation({ workflow }: { workflow: WorkflowDetail }) {
  const router = useRouter();
  const { busy, error, run } = useAction(() => router.refresh());
  const { inactive } = workflow;
  return (
    <section className="rounded-[1.25rem] bg-caution px-6 py-5">
      <h2 className="text-xl font-semibold tracking-tight">
        {count(inactive.length, "cargo precisa", "cargos precisam")} entrar em
        atividade
      </h2>
      <p className="mt-2 max-w-[70ch] leading-relaxed">
        {inactive.map(({ name }) => name).join(", ")}.
      </p>
      <p className="mt-2 max-w-[70ch] leading-relaxed text-muted">
        Ativar um cargo permite que ele receba tarefas. Isso não gasta nada, e
        você pode pausá-lo depois na página do funcionário.
      </p>
      {workflow.can_activate ? (
        <Button
          variant="primary"
          className="mt-4"
          aria-disabled={busy}
          onClick={() => run(() => api.activateTeam(workflow.code))}
        >
          {busy ? "Ativando…" : "Ativar equipe"}
        </Button>
      ) : (
        <p className="mt-2 text-muted">Peça a quem administra os agentes.</p>
      )}
      {error ? (
        <p role="alert" className="mt-3 text-danger">
          {error}
        </p>
      ) : null}
    </section>
  );
}
