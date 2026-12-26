"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import {
  BUDGET_ERROR,
  BudgetField,
  validBudget,
} from "@/components/missions/budget-field";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/field";
import { Notice } from "@/components/ui/message";
import { api, type WorkflowDetail, type WorkflowInput } from "@/services/api";

export function WorkflowForm({ workflow }: { workflow: WorkflowDetail }) {
  const router = useRouter();
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [budget, setBudget] = useState(
    Number(workflow.default_budget_usd).toFixed(2),
  );
  const [missing, setMissing] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    const empty = workflow.inputs
      .filter(
        ({ id, required }) => required && (answers[id] ?? "").trim().length < 3,
      )
      .map(({ id }) => id);
    setMissing(empty);
    if (empty[0]) {
      setError(null);
      document.getElementById(`input-${empty[0]}`)?.focus();
      return;
    }
    if (!validBudget(budget)) {
      setError(BUDGET_ERROR);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const { id } = await api.startWorkflow(workflow.code, answers, budget);
      router.push(`/missions/${id}`);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Não foi possível iniciar o workflow.",
      );
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="grid grid-cols-1 gap-6">
      <p className="max-w-[65ch] leading-relaxed text-muted">
        O que você escrever é enviado ao Claude, da Anthropic. Não inclua senhas
        nem dados que não possam sair daqui.
      </p>
      {workflow.notice ? <Notice>{workflow.notice}</Notice> : null}
      {workflow.inputs.map((input) => (
        <Answer
          key={input.id}
          input={input}
          value={answers[input.id] ?? ""}
          missing={missing.includes(input.id)}
          onChange={(value) => setAnswers({ ...answers, [input.id]: value })}
        />
      ))}
      <BudgetField value={budget} onChange={setBudget} />
      <div>
        {error ? (
          <p role="alert" className="mb-3 text-danger">
            {error}
          </p>
        ) : null}
        <Button type="submit" variant="primary" aria-disabled={busy}>
          {busy ? "Preparando…" : "Preparar missão"}
        </Button>
        <p className="mt-2 text-sm text-muted">
          Você ainda aprova o plano na próxima tela, antes de qualquer gasto.
        </p>
      </div>
    </form>
  );
}

function Answer({
  input,
  value,
  missing,
  onChange,
}: {
  input: WorkflowInput;
  value: string;
  missing: boolean;
  onChange: (value: string) => void;
}) {
  const id = `input-${input.id}`;
  const shared = {
    id,
    value,
    maxLength: 6000,
    "aria-required": input.required,
    "aria-invalid": missing ? true : undefined,
    "aria-describedby": missing ? `${id}-hint ${id}-error` : `${id}-hint`,
  };
  return (
    <div>
      <label htmlFor={id} className="font-medium">
        {input.label}
        {input.required ? null : (
          <span className="font-normal text-muted"> (opcional)</span>
        )}
      </label>
      <p
        id={`${id}-hint`}
        className="mt-0.5 mb-2 max-w-[70ch] text-[15px] leading-relaxed text-muted"
      >
        {input.hint}
        {input.example ? ` Exemplo: ${input.example}` : null}
      </p>
      {input.long ? (
        <Textarea
          rows={4}
          {...shared}
          onChange={(event) => onChange(event.target.value)}
        />
      ) : (
        <Input {...shared} onChange={(event) => onChange(event.target.value)} />
      )}
      {missing ? (
        <p id={`${id}-error`} className="mt-1.5 text-danger">
          Preencha este campo.
        </p>
      ) : null}
    </div>
  );
}
