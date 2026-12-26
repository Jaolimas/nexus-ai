"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { api, type AgentStatus } from "@/services/api";

const message = (cause: unknown) =>
  cause instanceof Error ? cause.message : "A ação falhou.";

export function StatusButton({
  code,
  status,
}: {
  code: string;
  status: AgentStatus;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const active = status === "active";

  async function change() {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.setAgentStatus(code, active ? "paused" : "active");
      router.refresh();
    } catch (cause) {
      setError(message(cause));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <Button
        variant={active ? "secondary" : "primary"}
        onClick={change}
        aria-disabled={busy}
      >
        {active ? "Pausar agente" : "Ativar agente"}
      </Button>
      {error ? (
        <p role="alert" className="mt-3 max-w-[65ch] text-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}

export function TaskForm({ code, name }: { code: string; name: string }) {
  const router = useRouter();
  const [objective, setObjective] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    if (objective.trim().length < 10) {
      setError("Descreva a tarefa com pelo menos 10 caracteres.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const { id } = await api.startRun(code, objective);
      router.push(`/tasks/${id}`);
    } catch (cause) {
      setError(message(cause));
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate>
      <label
        htmlFor="objective"
        className="text-xl font-semibold tracking-tight"
      >
        Dar uma tarefa para {name}
      </label>
      <p
        id="objective-help"
        className="mt-1 mb-3 max-w-[65ch] leading-relaxed text-muted"
      >
        Diga o que você quer saber ou decidir e o contexto que importa. O texto
        é enviado à API do Claude, da Anthropic: não inclua senhas nem dados que
        não possam sair daqui.
      </p>
      <Textarea
        id="objective"
        rows={5}
        maxLength={4000}
        value={objective}
        onChange={(event) => setObjective(event.target.value)}
        aria-describedby={
          error ? "objective-help objective-error" : "objective-help"
        }
        aria-invalid={error ? true : undefined}
      />
      {error ? (
        <p id="objective-error" role="alert" className="mt-2 text-danger">
          {error}
        </p>
      ) : null}
      <Button
        type="submit"
        variant="primary"
        className="mt-4"
        aria-disabled={busy}
      >
        {busy ? "Enviando…" : "Enviar tarefa"}
      </Button>
    </form>
  );
}
