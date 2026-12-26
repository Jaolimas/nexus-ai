"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { MissionStatusLabel } from "@/components/missions/mission-status";
import { Button, buttonStyles } from "@/components/ui/button";
import {
  BUDGET_ERROR,
  BudgetField,
  validBudget,
} from "@/components/missions/budget-field";
import { Textarea } from "@/components/ui/field";
import { Message, PermissionDenied, StaleAlert } from "@/components/ui/message";
import { Skeleton } from "@/components/ui/skeleton";
import { usePolling } from "@/hooks/use-polling";
import { dateTime, money } from "@/lib/format";
import { api, type MissionSummary } from "@/services/api";

export function MissionBoard() {
  const { data, error, denied } = usePolling(api.missions, 5000);
  if (denied) return <PermissionDenied />;
  return (
    <div className="grid grid-cols-1 gap-10">
      {error ? <StaleAlert error={error} readAt={null} /> : null}
      {data === null && !error ? <Skeleton className="h-96" /> : null}
      {data?.problem ? (
        <Message
          title="Ainda não dá para criar uma missão"
          action={
            <Link href="/employees" className={buttonStyles("primary")}>
              Abrir funcionários
            </Link>
          }
        >
          {data.problem}
        </Message>
      ) : null}
      {data && !data.problem ? (
        <MissionForm defaultBudget={data.default_budget_usd} />
      ) : null}
      {data ? (
        <p className="max-w-[65ch] leading-relaxed text-muted">
          Para trabalhos comuns, como campanha, fornecedores ou saúde
          financeira, use um{" "}
          <Link
            href="/workflows"
            className="text-accent underline-offset-4 hover:underline"
          >
            workflow
          </Link>
          , com o plano já pronto.
        </p>
      ) : null}
      {data && data.items.length > 0 ? (
        <section>
          <h2 className="mb-4 text-xl font-semibold tracking-tight">
            Suas missões
          </h2>
          <MissionItems missions={data.items} />
        </section>
      ) : null}
    </div>
  );
}

export function MissionItems({ missions }: { missions: MissionSummary[] }) {
  return (
    <ul className="divide-y divide-line card">
      {missions.map((mission) => (
        <li key={mission.id}>
          <Link
            href={`/missions/${mission.id}`}
            className="grid gap-x-6 gap-y-2 px-5 py-4 transition-colors hover:bg-fill sm:grid-cols-[1fr_auto]"
          >
            <span className="min-w-0">
              <span className="line-clamp-2 font-medium break-words">
                {mission.title}
              </span>
              <time
                dateTime={mission.created_at}
                className="mt-1 block text-sm text-muted"
              >
                {dateTime.format(new Date(mission.created_at))}
                {mission.workflow ? `, ${mission.workflow.name}` : null}
              </time>
            </span>
            <span className="flex items-center gap-4 sm:flex-col sm:items-end sm:gap-1">
              <MissionStatusLabel status={mission.status} />
              <span className="text-sm text-muted tabular-nums">
                {money(mission.estimated_cost_usd)}
              </span>
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function MissionForm({
  defaultBudget,
  title = "Qual é o objetivo?",
  placeholder,
}: {
  defaultBudget: string;
  title?: string;
  placeholder?: string;
}) {
  const router = useRouter();
  const [objective, setObjective] = useState("");
  const [budget, setBudget] = useState(Number(defaultBudget).toFixed(2));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    if (objective.trim().length < 20) {
      setError("Descreva o objetivo com pelo menos 20 caracteres.");
      return;
    }
    if (!validBudget(budget)) {
      setError(BUDGET_ERROR);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const { id } = await api.createMission(objective, budget);
      router.push(`/missions/${id}`);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Não foi possível criar a missão.",
      );
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate>
      <label
        htmlFor="objective"
        className="text-xl font-semibold tracking-tight"
      >
        {title}
      </label>
      <p
        id="objective-help"
        className="mt-1 mb-3 max-w-[65ch] leading-relaxed text-muted"
      >
        O CEO monta um plano, o COO valida e você decide antes de a equipe
        começar. O texto é enviado ao Claude, da Anthropic: não inclua senhas
        nem dados que não possam sair daqui.
      </p>
      <Textarea
        id="objective"
        rows={5}
        maxLength={4000}
        placeholder={placeholder}
        value={objective}
        onChange={(event) => setObjective(event.target.value)}
        aria-describedby={
          error ? "objective-help mission-error" : "objective-help"
        }
        aria-invalid={error ? true : undefined}
      />
      <BudgetField value={budget} onChange={setBudget} />
      {error ? (
        <p id="mission-error" role="alert" className="mt-3 text-danger">
          {error}
        </p>
      ) : null}
      <Button
        type="submit"
        variant="primary"
        className="mt-5"
        aria-disabled={busy}
      >
        {busy ? "Criando…" : "Criar missão"}
      </Button>
    </form>
  );
}
