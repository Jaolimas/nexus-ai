"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import {
  ExternalSource,
  externalSource,
} from "@/components/agents/external-source";
import {
  Confidential,
  ResultView,
  Section,
} from "@/components/agents/result-view";
import { TraceView } from "@/components/trace/trace-view";
import { ApprovalSummary } from "@/components/approvals/approval-summary";
import { RunStatusLabel } from "@/components/agents/run-status";
import { Button } from "@/components/ui/button";
import { Message, PermissionDenied, StaleAlert } from "@/components/ui/message";
import { Skeleton } from "@/components/ui/skeleton";
import { usePolling } from "@/hooks/use-polling";
import { count, dateTime, duration, money } from "@/lib/format";
import { api, type RunDetail, type RunStep } from "@/services/api";

const link = "text-accent underline-offset-4 hover:underline";
const stepStates = { ok: null, error: "Não funcionou", denied: "Recusada" };

export function RunReport({ id }: { id: string }) {
  const [finished, setFinished] = useState(false);
  const read = useCallback(
    async (signal: AbortSignal) => {
      const run = await api.run(id, signal);
      setFinished(run.status !== "running");
      return run;
    },
    [id],
  );
  const {
    data: run,
    error,
    denied,
  } = usePolling(read, finished ? 60_000 : 1500);
  if (denied) return <PermissionDenied />;
  if (!run)
    return error ? (
      <Message title="Não foi possível abrir a tarefa">{error}</Message>
    ) : (
      <Skeleton className="h-96" />
    );
  return (
    <div className="grid grid-cols-1 gap-10">
      {error ? <StaleAlert error={error} readAt={null} /> : null}
      {run.confidential ? <Confidential what="Esta tarefa" /> : null}
      <Overview run={run} />
      {run.approvals.length > 0 ? (
        <Section title="Ações pedidas nesta tarefa">
          <ul className="divide-y divide-line card">
            {run.approvals.map((item) => (
              <ApprovalSummary key={item.id} item={item} />
            ))}
          </ul>
        </Section>
      ) : null}
      {run.result && "structured_result" in run.result ? (
        <ResultView
          result={run.result}
          showProposals={run.approvals.length === 0 || run.status === "blocked"}
          sourceHref={(source) =>
            source.startsWith("T")
              ? `/missions/${run.mission_id}#${source}`
              : `#${source}`
          }
        />
      ) : run.result ? (
        <Section title="Resultado">
          <p className="max-w-[66ch] font-voice text-[1.3125rem] leading-[1.6]">
            {run.result.summary}
          </p>
        </Section>
      ) : null}
      <Steps steps={run.steps} running={run.status === "running"} />
      {run.memories.length > 0 ? (
        <Section title="Memórias entregues ao agente">
          <ul className="divide-y divide-line card">
            {run.memories.map(({ ref, content }) => (
              <li
                key={ref}
                id={ref}
                className="scroll-mt-16 px-5 py-3.5 leading-relaxed target:bg-fill"
              >
                {ref.slice(1)}.{" "}
                {content ?? (
                  <span className="text-muted">
                    Apagada depois desta tarefa.
                  </span>
                )}
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      <TraceView
        path={`/agent-runs/${run.id}/trace`}
        running={run.status === "running"}
      />
    </div>
  );
}

function Overview({ run }: { run: RunDetail }) {
  return (
    <section className="card px-6 py-5">
      <p className="max-w-[75ch] leading-relaxed break-words whitespace-pre-wrap">
        {run.objective}
      </p>
      <div className="mt-5 flex flex-wrap items-center gap-x-8 gap-y-3">
        <span role="status">
          <RunStatusLabel status={run.status} />
        </span>
        <Link href={`/employees/${run.agent.code}`} className={link}>
          {run.agent.name}
        </Link>
        <span className="text-[15px] text-muted">
          {dateTime.format(new Date(run.created_at))}
          {run.finished_at
            ? `, levou ${duration(run.created_at, run.finished_at)}`
            : null}
        </span>
        {run.estimated_cost_usd ? (
          <span className="text-[15px] text-muted">
            Custo estimado: {money(run.estimated_cost_usd)}
          </span>
        ) : null}
        {run.parent_run_id ? (
          <Link href={`/tasks/${run.parent_run_id}`} className={link}>
            Ver a tarefa que originou esta
          </Link>
        ) : null}
      </div>
      {run.mission_id ? (
        <Link
          href={`/missions/${run.mission_id}`}
          className={`mt-4 inline-block ${link}`}
        >
          Ver a missão desta etapa
        </Link>
      ) : null}
      {run.status === "running" && !run.parent_run_id && !run.mission_id ? (
        <Cancel run={run} />
      ) : null}
      {run.error_message ? (
        <p className="mt-4 text-danger">{run.error_message}</p>
      ) : null}
    </section>
  );
}

function Cancel({ run }: { run: RunDetail }) {
  const [requested, setRequested] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function cancel() {
    if (requested) return;
    setRequested(true);
    setError(null);
    try {
      await api.cancelRun(run.id);
    } catch (cause) {
      setRequested(false);
      setError(
        cause instanceof Error ? cause.message : "Não foi possível cancelar.",
      );
    }
  }

  if (run.cancel_requested || requested)
    return (
      <p className="mt-4 text-muted">
        Cancelando assim que a etapa atual terminar.
      </p>
    );
  return (
    <div className="mt-5">
      <Button onClick={cancel}>Cancelar tarefa</Button>
      {error ? (
        <p role="alert" className="mt-2 text-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}

const pretty = (value: unknown) =>
  typeof value === "string" ? value : JSON.stringify(value, null, 2);

/** A skill avisa quando um número da entrada não aparece nas fontes citadas. */
const dependsOnPremises = ({ skill_version, result }: RunStep) =>
  skill_version !== null &&
  typeof result === "object" &&
  result !== null &&
  "unverified" in result;

function Steps({ steps, running }: { steps: RunStep[]; running: boolean }) {
  if (steps.length === 0)
    return running ? (
      <p className="text-muted">O agente está analisando o pedido.</p>
    ) : null;
  return (
    <Section title={count(steps.length, "consulta feita", "consultas feitas")}>
      <ol className="divide-y divide-line card">
        {steps.map((step) => {
          const source = externalSource(step.result);
          return (
            <li
              key={step.position}
              id={`R${step.position}`}
              className="scroll-mt-16 target:bg-fill"
            >
              <details className="px-5 py-3.5">
                <summary className="cursor-pointer">
                  {step.position}. {step.label}
                  {step.skill_version ? (
                    <span className="ml-3 text-sm text-muted">
                      Skill, versão {step.skill_version}
                    </span>
                  ) : null}
                  {source ? (
                    <span className="ml-3 text-sm text-muted">
                      Fonte externa
                    </span>
                  ) : null}
                  {dependsOnPremises(step) ? (
                    <span className="ml-3 text-sm text-warning">
                      Usa números sem fonte
                    </span>
                  ) : null}
                  {stepStates[step.status] ? (
                    <span className="ml-3 text-sm text-warning">
                      {stepStates[step.status]}
                    </span>
                  ) : null}
                </summary>
                {step.child_run_id ? (
                  <Link
                    href={`/tasks/${step.child_run_id}`}
                    className={`mt-3 inline-block ${link}`}
                  >
                    Abrir a tarefa delegada
                  </Link>
                ) : null}
                {source ? <ExternalSource source={source} /> : null}
                <h3 className="mt-3 text-sm text-muted">Pedido do agente</h3>
                <pre className="mt-1 text-sm break-words whitespace-pre-wrap">
                  {pretty(step.arguments)}
                </pre>
                <h3 className="mt-3 text-sm text-muted">Resposta</h3>
                <pre className="mt-1 max-h-80 overflow-auto text-sm break-words whitespace-pre-wrap">
                  {pretty(step.result)}
                </pre>
              </details>
            </li>
          );
        })}
      </ol>
    </Section>
  );
}
