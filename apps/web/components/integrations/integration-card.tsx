"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { count, dateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import {
  api,
  type Integration,
  type IntegrationReading,
  type IntegrationState,
} from "@/services/api";

const link = "text-accent underline-offset-4 hover:underline";

const states: Record<IntegrationState, { label: string; tone: string }> = {
  ok: { label: "Funcionando", tone: "text-success" },
  failing: { label: "Com falha", tone: "text-danger" },
  unused: { label: "Pronta, ainda sem consultas", tone: "text-muted" },
  disabled: { label: "Desligada", tone: "text-warning" },
  not_configured: { label: "Falta configurar", tone: "text-warning" },
};

const errors: Record<string, string> = {
  timeout: "a fonte demorou demais",
  unavailable: "a fonte estava fora do ar",
  unauthorized: "a chave foi recusada",
  rate_limited: "o limite de uso da fonte acabou",
  invalid_response: "a fonte respondeu em outro formato",
  too_large: "a resposta era grande demais",
};

const windows: Record<number, string> = {
  60: "no último minuto",
  3600: "na última hora",
  86400: "nas últimas 24 horas",
};

const when = (value: string) => dateTime.format(new Date(value));

export function IntegrationCard({
  integration: item,
  canManage,
}: {
  integration: Integration;
  canManage: boolean;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState<"check" | "toggle" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reading, setReading] = useState<IntegrationReading | null>(null);
  const state = states[item.state];

  async function act(action: "check" | "toggle") {
    if (busy) return;
    setBusy(action);
    setError(null);
    setReading(null);
    try {
      if (action === "check") setReading(await api.checkIntegration(item.id));
      else await api.setIntegration(item.id, !item.enabled);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "A ação falhou.");
    } finally {
      setBusy(null);
      router.refresh();
    }
  }

  return (
    <li className="card px-5 py-5 sm:px-6">
      <div className="flex flex-wrap items-start justify-between gap-x-8 gap-y-4">
        <div className="min-w-0 flex-1 basis-72">
          <h2 className="text-xl font-semibold tracking-tight">{item.name}</h2>
          <p className="mt-0.5 text-[15px] text-muted">{item.provides}</p>
          <p className={cn("mt-2 text-[15px] font-medium", state.tone)}>
            {state.label}
          </p>
        </div>
        {canManage && item.configured ? (
          <div className="flex flex-wrap gap-2">
            {item.enabled ? (
              <Button
                onClick={() => act("check")}
                aria-disabled={busy !== null}
                aria-label={`Testar ${item.name}`}
              >
                {busy === "check" ? "Testando…" : "Testar"}
              </Button>
            ) : null}
            <Button
              variant="ghost"
              onClick={() => act("toggle")}
              aria-disabled={busy !== null}
              aria-label={`${item.enabled ? "Desligar" : "Ligar"} ${item.name}`}
            >
              {item.enabled ? "Desligar" : "Ligar"}
            </Button>
          </div>
        ) : null}
      </div>

      {item.configured ? null : (
        <p className="mt-4 max-w-[70ch] leading-relaxed">
          Esta fonte precisa de {item.key_label}. Coloque o valor em{" "}
          <code>{item.key_variable}</code> no arquivo <code>.env</code> e
          reinicie a NEXUS. O uso é gratuito:{" "}
          <a
            href={item.terms_url}
            target="_blank"
            rel="noreferrer"
            className={link}
          >
            veja as regras de {item.name}
          </a>
          . Até lá, os agentes trabalham sem esta fonte.
        </p>
      )}
      <div aria-live="polite">
        {error ? <p className="mt-4 text-danger">{error}</p> : null}
        {reading ? <Received reading={reading} /> : null}
      </div>

      <dl className="mt-5 grid gap-x-8 gap-y-4 border-t border-line pt-4 text-[15px] sm:grid-cols-3">
        <div>
          <dt className="text-sm text-muted">Última resposta</dt>
          <dd className="mt-0.5">
            {item.last_success_at ? when(item.last_success_at) : "Nenhuma"}
            {item.state === "failing" && item.last_failure_at ? (
              <span className="block text-sm text-danger">
                Falhou em {when(item.last_failure_at)}
                {item.last_error && errors[item.last_error]
                  ? `: ${errors[item.last_error]}`
                  : null}
              </span>
            ) : null}
          </dd>
        </div>
        <div>
          <dt className="text-sm text-muted">Limite de consultas</dt>
          {item.limits.map((limit) => (
            <dd key={limit.window_seconds} className="mt-0.5">
              {limit.used} de {limit.calls}{" "}
              {windows[limit.window_seconds] ??
                `em ${limit.window_seconds} segundos`}
            </dd>
          ))}
        </div>
        <div>
          <dt className="text-sm text-muted">Uso em 30 dias</dt>
          <dd className="mt-0.5">
            {count(item.network_calls_30d, "consulta", "consultas")} à fonte,{" "}
            {item.cached_calls_30d} do cache
          </dd>
        </div>
      </dl>

      <details className="mt-4 text-[15px]">
        <summary className="cursor-pointer text-muted hover:text-ink">
          Quem usa e condições de uso
        </summary>
        <div className="mt-3 grid max-w-[75ch] gap-2 leading-relaxed">
          <p>
            {item.agents.length > 0
              ? `Usada por ${item.agents.map((agent) => agent.name).join(", ")}.`
              : "Nenhum agente pronto usa esta fonte ainda."}
          </p>
          <p>{item.terms}</p>
          <p>
            {item.attribution}. Uma resposta vale por{" "}
            {cacheTime(item.cache_seconds)} antes de uma nova consulta.
          </p>
          <a
            href={item.terms_url}
            target="_blank"
            rel="noreferrer"
            className={cn(link, "justify-self-start")}
          >
            Condições da fonte
          </a>
        </div>
      </details>
    </li>
  );
}

function cacheTime(seconds: number) {
  return seconds < 3600
    ? count(seconds / 60, "minuto", "minutos")
    : count(seconds / 3600, "hora", "horas");
}

function Received({ reading }: { reading: IntegrationReading }) {
  return (
    <div className="mt-4 rounded-xl bg-canvas px-4 py-3">
      <p>
        Respondeu em {when(reading.fetched_at)}.{" "}
        <a href={reading.url} target="_blank" rel="noreferrer" className={link}>
          Abrir na fonte
        </a>
      </p>
      <pre className="mt-2 max-h-60 overflow-auto text-sm break-words whitespace-pre-wrap text-muted">
        {JSON.stringify(reading.data, null, 2)}
      </pre>
    </div>
  );
}
