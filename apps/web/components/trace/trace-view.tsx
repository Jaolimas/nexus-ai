"use client";

import { useCallback, useState } from "react";
import { Section } from "@/components/agents/result-view";
import { Button } from "@/components/ui/button";
import { StaleAlert } from "@/components/ui/message";
import { Skeleton } from "@/components/ui/skeleton";
import { usePolling } from "@/hooks/use-polling";
import {
  approvalStatusNames,
  count,
  decimal,
  elapsed,
  missionStatusNames,
  money,
  runStatusNames,
} from "@/lib/format";
import { layout, type Row } from "@/lib/trace";
import { cn } from "@/lib/utils";
import { api, type Trace } from "@/services/api";

const integer = new Intl.NumberFormat("pt-BR");
const statusNames: Record<string, string> = {
  ...approvalStatusNames,
  ...missionStatusNames,
  ...runStatusNames,
  error: "Falhou",
  denied: "Recusada",
};
const troubled = new Set(["failed", "error", "denied", "blocked", "uncertain"]);
/** Situações normais não precisam ser ditas em cada linha. */
const quiet = new Set(["ok", "completed", "executed"]);

/** O passo a passo só é lido quando a pessoa pede. */
export function TraceView({
  path,
  running,
}: {
  path: string;
  running: boolean;
}) {
  const [open, setOpen] = useState(false);
  return (
    <Section title="Rastro da execução">
      {open ? (
        <TraceTable path={path} running={running} />
      ) : (
        <>
          <p className="mb-4 max-w-[70ch] leading-relaxed text-muted">
            Cada etapa, chamada à IA, consulta e aprovação, com o tempo e o
            custo.
          </p>
          <Button onClick={() => setOpen(true)}>Ver o rastro</Button>
        </>
      )}
    </Section>
  );
}

function TraceTable({ path, running }: { path: string; running: boolean }) {
  const read = useCallback(
    async (signal: AbortSignal) => ({
      trace: await api.trace(path, signal),
      now: Date.now(),
    }),
    [path],
  );
  const { data, error } = usePolling(read, running ? 3000 : 60_000);
  if (!data)
    return error ? (
      <p role="alert" className="text-danger">
        {error}
      </p>
    ) : (
      <Skeleton className="h-64" />
    );
  const rows = layout(data.trace.spans, data.now);
  return (
    <div className="grid grid-cols-1 gap-4">
      {error ? <StaleAlert error={error} readAt={null} /> : null}
      <Totals trace={data.trace} />
      <ol className="divide-y divide-line card">
        {rows.map((row) => (
          <Line key={row.id} row={row} now={data.now} />
        ))}
      </ol>
      <p className="max-w-[70ch] text-sm leading-relaxed text-muted">
        As barras mostram a ordem e a duração. Esperas longas aparecem
        encurtadas; o tempo escrito é o real.
        {data.trace.correlation_id ? (
          <span className="block break-all">
            Código para suporte: {data.trace.correlation_id}
          </span>
        ) : null}
      </p>
    </div>
  );
}

function Totals({ trace }: { trace: Trace }) {
  const calls = trace.spans.filter(({ kind }) => kind === "model");
  const tools = trace.spans.filter(({ kind }) => kind === "tool");
  const cost = calls.reduce((sum, span) => sum + Number(span.cost ?? 0), 0);
  return (
    <p className="text-[15px]">
      {count(calls.length, "chamada à IA", "chamadas à IA")},{" "}
      {count(tools.length, "consulta", "consultas")} e {money(String(cost))} de
      custo estimado.
    </p>
  );
}

function Line({ row, now }: { row: Row; now: number }) {
  const seconds =
    ((row.ended_at ? Date.parse(row.ended_at) : now) -
      Date.parse(row.started_at)) /
    1000;
  const bad = troubled.has(row.status);
  const state = quiet.has(row.status)
    ? null
    : (statusNames[row.status] ?? row.status);
  return (
    <li className="grid gap-x-6 gap-y-2 px-4 py-2.5 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] sm:items-center">
      <div
        className="min-w-0 text-[15px]"
        style={{ paddingLeft: `${Math.min(row.depth, 5) * 0.875}rem` }}
      >
        <span className={cn(row.kind === "agent" && "font-medium")}>
          {row.name}
        </span>
        {row.kind === "agent" || row.kind === "approval" ? (
          <span className="text-muted">, {row.agent}</span>
        ) : null}
        {state ? (
          <span
            className={cn("ml-2 text-sm", bad ? "text-danger" : "text-muted")}
          >
            {state}
          </span>
        ) : null}
        {row.model ? (
          <span className="block text-sm text-muted">
            {integer.format(row.input_tokens ?? 0)} tokens lidos,{" "}
            {integer.format(row.output_tokens ?? 0)} gerados,{" "}
            {money(row.cost ?? "0")}
          </span>
        ) : null}
        {bad && row.detail && row.kind !== "model" ? (
          <span className="block text-sm text-muted">{row.detail}</span>
        ) : null}
      </div>
      <div className="grid grid-cols-[1fr_5.5rem] items-center gap-3">
        <span aria-hidden="true" className="relative h-2.5 rounded bg-line/50">
          <span
            className={cn(
              "absolute inset-y-0 min-w-1 rounded",
              bad
                ? "bg-danger"
                : row.kind === "model" || row.kind === "tool"
                  ? "bg-accent"
                  : "bg-control",
            )}
            style={{
              left: `min(${row.left}%, calc(100% - 0.25rem))`,
              width: `${row.width}%`,
            }}
          />
        </span>
        <span className="text-right text-sm text-muted tabular-nums">
          {seconds < 1
            ? `${Math.round(seconds * 1000)} ms`
            : seconds < 10
              ? `${decimal.format(seconds)} s`
              : elapsed(seconds)}
        </span>
      </div>
    </li>
  );
}
