"use client";

import Link from "next/link";
import { useState } from "react";
import {
  Confidential,
  ResultView,
  Section,
} from "@/components/agents/result-view";
import { ApprovalCard } from "@/components/approvals/approval-card";
import { ApprovalSummary } from "@/components/approvals/approval-summary";
import {
  MissionStatusLabel,
  TaskStatusLabel,
} from "@/components/missions/mission-status";
import { TraceView } from "@/components/trace/trace-view";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/field";
import { Message, PermissionDenied, StaleAlert } from "@/components/ui/message";
import { Skeleton } from "@/components/ui/skeleton";
import { useAction } from "@/hooks/use-action";
import { useMission } from "@/hooks/use-mission";
import { count, dateTime, duration, money, time } from "@/lib/format";
import {
  api,
  type MissionDelivery,
  type MissionDetail,
  type MissionTask,
} from "@/services/api";

const link = "text-accent underline-offset-4 hover:underline";

export function MissionView({ id }: { id: string }) {
  const { data: mission, error, denied, refresh } = useMission(id);
  if (denied) return <PermissionDenied />;
  if (!mission)
    return error ? (
      <Message title="Não foi possível abrir a missão">{error}</Message>
    ) : (
      <Skeleton className="h-96" />
    );
  return (
    <div className="grid grid-cols-1 gap-10">
      {error ? <StaleAlert error={error} readAt={null} /> : null}
      {mission.confidential ? <Confidential what="Esta missão" /> : null}
      <Overview mission={mission} onChange={refresh} />
      {mission.status === "awaiting_approval" ? (
        // Uma versão nova do plano começa com o formulário limpo.
        <Decision
          key={mission.plan_version}
          mission={mission}
          onChange={refresh}
        />
      ) : null}
      <Actions mission={mission} onChange={refresh} />
      {mission.report && mission.finished_at ? (
        <p>
          <Link href={`/reports/${mission.id}`} className={link}>
            Abrir na página de relatórios
          </Link>
        </p>
      ) : null}
      {mission.report ? (
        <ResultView
          title="Relatório final"
          result={mission.report}
          sourceHref={(source) => `#${source}`}
        />
      ) : null}
      {mission.tasks.length > 0 ? (
        <Section
          title={count(
            mission.tasks.length,
            "tarefa no plano",
            "tarefas no plano",
          )}
        >
          <ol className="divide-y divide-line card">
            {mission.tasks.map((task) => (
              <Task
                key={task.key}
                task={task}
                paused={mission.status === "interrupted"}
              />
            ))}
          </ol>
        </Section>
      ) : null}
      <Timeline mission={mission} />
      <TraceView
        path={`/missions/${mission.id}/trace`}
        running={["planning", "running"].includes(mission.status)}
      />
    </div>
  );
}

function ActionError({ error }: { error: string | null }) {
  return error ? (
    <p role="alert" className="mt-3 text-danger">
      {error}
    </p>
  ) : null;
}

/** As que esperam decisão vêm abertas; as outras, em uma linha cada. */
function Actions({ mission, onChange }: PartProps) {
  const open = mission.actions.filter(({ status }) => status === "pending");
  const rest = mission.actions.filter(({ status }) => status !== "pending");
  if (mission.actions.length === 0) return null;
  return (
    <Section title="Ações da missão">
      <div className="grid grid-cols-1 gap-4">
        {open.length > 0 ? (
          <>
            <p className="max-w-[70ch] leading-relaxed text-muted">
              A missão continua quando todas tiverem uma decisão.
            </p>
            <ul className="grid grid-cols-1 gap-4">
              {open.map((item) => (
                <ApprovalCard key={item.id} item={item} onDone={onChange} />
              ))}
            </ul>
          </>
        ) : null}
        {rest.length > 0 ? (
          <ul className="divide-y divide-line card">
            {rest.map((item) => (
              <ApprovalSummary key={item.id} item={item} />
            ))}
          </ul>
        ) : null}
      </div>
    </Section>
  );
}

type PartProps = { mission: MissionDetail; onChange: () => void };

function Overview({ mission, onChange }: PartProps) {
  const cancel = useAction(onChange);
  const working = mission.status === "planning" || mission.status === "running";
  return (
    <section className="card px-6 py-5">
      <h2 className="text-xl font-semibold tracking-tight break-words">
        {mission.title}
      </h2>
      {mission.workflow ? (
        <p className="mt-1 text-[15px] text-muted">
          Criada pelo workflow{" "}
          <Link href={`/workflows/${mission.workflow.code}`} className={link}>
            {mission.workflow.name}
          </Link>
          , versão {mission.workflow.version}
        </p>
      ) : null}
      <p className="mt-2 max-w-[75ch] leading-relaxed break-words whitespace-pre-wrap text-muted">
        {mission.objective}
      </p>
      <div className="mt-5 flex flex-wrap items-center gap-x-8 gap-y-3">
        <span role="status">
          <MissionStatusLabel status={mission.status} />
        </span>
        <span className="text-[15px] text-muted">
          {dateTime.format(new Date(mission.created_at))}
          {mission.finished_at
            ? `, terminou em ${duration(mission.created_at, mission.finished_at)}`
            : null}
        </span>
        <span className="text-[15px] text-muted">
          Uso de IA: {money(mission.estimated_cost_usd)} de{" "}
          {money(mission.budget_usd)}
        </span>
      </div>
      {mission.message ? (
        <p className="mt-4 max-w-[75ch] leading-relaxed text-warning">
          {mission.message}
        </p>
      ) : null}
      {mission.status === "interrupted" ? (
        <Resume mission={mission} onChange={onChange} />
      ) : null}
      {working && mission.cancel_requested ? (
        <p className="mt-4 text-muted">
          Cancelando assim que a etapa atual terminar.
        </p>
      ) : working ||
        mission.status === "interrupted" ||
        mission.status === "awaiting_actions" ? (
        <Button
          className="mt-5"
          aria-disabled={cancel.busy}
          onClick={() => cancel.run(() => api.cancelMission(mission.id))}
        >
          Cancelar missão
        </Button>
      ) : null}
      <ActionError error={cancel.error} />
    </section>
  );
}

function Resume({ mission, onChange }: PartProps) {
  const [budget, setBudget] = useState(Number(mission.budget_usd).toFixed(2));
  const { busy, error, run } = useAction(onChange);
  return (
    <form
      className="mt-5"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        void run(() => api.resumeMission(mission.id, budget));
      }}
    >
      <label htmlFor="resume-budget" className="mb-1.5 block font-medium">
        Limite de gasto da missão (US$)
      </label>
      <div className="flex flex-wrap gap-3">
        <Input
          id="resume-budget"
          type="number"
          inputMode="decimal"
          min="0.50"
          max="20"
          step="0.10"
          value={budget}
          onChange={(event) => setBudget(event.target.value)}
          className="max-w-40"
        />
        <Button
          type="submit"
          variant="primary"
          className="h-11"
          aria-disabled={busy}
        >
          Retomar missão
        </Button>
      </div>
      <p className="mt-1.5 text-sm text-muted">
        O valor inclui o que já foi usado. O que terminou não é refeito.
      </p>
      <ActionError error={error} />
    </form>
  );
}

function Decision({ mission, onChange }: PartProps) {
  const [comment, setComment] = useState("");
  const { busy, error, setError, run } = useAction(onChange);
  const review = mission.plan_review;

  function decide(action: "approve" | "change" | "reject") {
    if (action === "change" && comment.trim().length < 5) {
      setError("Diga o que precisa mudar no plano.");
      return;
    }
    void run(() =>
      api.decidePlan(mission.id, mission.plan_version, action, comment),
    );
  }

  return (
    <section className="rounded-[1.25rem] bg-caution px-6 py-5">
      <h2 className="text-xl font-semibold tracking-tight">
        O plano precisa da sua decisão
      </h2>
      <p className="mt-2 max-w-[70ch] leading-relaxed">
        {mission.plan_summary}
      </p>
      {review ? (
        <div className="mt-4 max-w-[70ch] leading-relaxed text-muted">
          <p>
            {review.approved
              ? "O COO validou o plano. "
              : "O COO manteve ressalvas. "}
            {review.summary}
          </p>
          {review.changes.length > 0 ? (
            <ul className="mt-2 list-disc pl-5">
              {review.changes.map((item, index) => (
                <li key={index}>{item}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
      {mission.plan_limitations.length > 0 ? (
        <>
          <h3 className="mt-4 font-medium">Limitações do plano</h3>
          <ul className="mt-1 max-w-[70ch] list-disc pl-5 leading-relaxed text-muted">
            {mission.plan_limitations.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </>
      ) : null}
      <p className="mt-4 max-w-[70ch] leading-relaxed text-muted">
        Leia as tarefas abaixo. Aprovar permite que os agentes analisem e
        escrevam. Salvar arquivos e enviar mensagens ainda vai pedir outra
        aprovação.
      </p>
      <label htmlFor="comment" className="mt-5 mb-1.5 block font-medium">
        O que mudar (só para pedir mudanças)
      </label>
      <Textarea
        id="comment"
        rows={3}
        maxLength={2000}
        value={comment}
        onChange={(event) => setComment(event.target.value)}
        aria-invalid={error ? true : undefined}
      />
      <ActionError error={error} />
      <div className="mt-4 flex flex-wrap gap-3">
        <Button
          variant="primary"
          aria-disabled={busy}
          onClick={() => decide("approve")}
        >
          Aprovar plano
        </Button>
        <Button aria-disabled={busy} onClick={() => decide("change")}>
          Pedir mudanças
        </Button>
        <Button
          variant="ghost"
          aria-disabled={busy}
          onClick={() => decide("reject")}
        >
          Recusar e encerrar
        </Button>
      </div>
    </section>
  );
}

function Task({ task, paused }: { task: MissionTask; paused: boolean }) {
  return (
    <li id={task.key} className="scroll-mt-16 px-5 py-4 target:bg-fill">
      <div className="grid gap-x-6 gap-y-2 sm:grid-cols-[1fr_auto]">
        <div className="min-w-0">
          <h3 className="font-medium break-words">
            {task.key}. {task.title}
          </h3>
          <p className="mt-1 text-sm text-muted">
            {task.agent.name}
            {task.depends_on.length > 0
              ? `, depois de ${task.depends_on.join(" e ")}`
              : null}
            {task.required ? null : ", opcional"}
          </p>
        </div>
        <TaskStatusLabel status={task.status} paused={paused} />
      </div>
      {task.error_message ? (
        <p className="mt-2 max-w-[75ch] leading-relaxed text-warning">
          {task.error_message}
        </p>
      ) : null}
      <details className="mt-3">
        <summary className="cursor-pointer text-[15px] text-muted">
          Pedido e critérios
        </summary>
        <p className="mt-2 max-w-[75ch] leading-relaxed whitespace-pre-wrap">
          {task.description}
        </p>
        <ol className="mt-3 max-w-[75ch] list-decimal pl-5 leading-relaxed text-muted">
          {task.acceptance_criteria.map((item, index) => (
            <li key={index}>{item}</li>
          ))}
        </ol>
      </details>
      {task.deliveries.map((delivery) => (
        <Delivery key={delivery.run_id} delivery={delivery} />
      ))}
    </li>
  );
}

function Delivery({ delivery }: { delivery: MissionDelivery }) {
  const { review } = delivery;
  return (
    <div className="mt-4 max-w-[75ch] leading-relaxed">
      {delivery.summary ? (
        <p className="font-voice text-lg">{delivery.summary}</p>
      ) : null}
      {delivery.error_message ? (
        <p className="text-muted">{delivery.error_message}</p>
      ) : null}
      {review ? (
        <details className="mt-2">
          <summary className="cursor-pointer text-[15px] text-muted">
            {review.reviewer.name}{" "}
            {review.approved ? "aprovou" : "pediu correção"}
          </summary>
          <p className="mt-2 font-voice text-lg">{review.summary}</p>
          <ol className="mt-2 list-decimal pl-5 text-muted">
            {review.criteria.map((item) => (
              <li key={item.number}>
                {item.met ? "Atendido" : "Não atendido"}: {item.note}
              </li>
            ))}
          </ol>
        </details>
      ) : null}
      <Link
        href={`/tasks/${delivery.run_id}`}
        className={`mt-2 inline-block text-[15px] ${link}`}
      >
        Abrir a entrega {delivery.version}
      </Link>
    </div>
  );
}

function Timeline({ mission }: { mission: MissionDetail }) {
  return (
    <Section title="Linha do tempo">
      <ol className="grid gap-2.5" aria-live="polite">
        {mission.events.map((event) => (
          <li key={event.id} className="grid grid-cols-[5rem_1fr] gap-3">
            <time
              dateTime={event.created_at}
              className="text-muted tabular-nums"
            >
              {time.format(new Date(event.created_at))}
            </time>
            <span className="break-words">{event.message}</span>
          </li>
        ))}
      </ol>
    </Section>
  );
}
