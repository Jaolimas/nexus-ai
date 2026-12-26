"use client";

import { PermissionDenied, StaleAlert } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { usePolling } from "@/hooks/use-polling";
import { decimal, time } from "@/lib/format";
import { cn } from "@/lib/utils";
import { api, type SystemStatus } from "@/services/api";

const componentNames: Record<string, string> = {
  postgres: "Banco de dados",
  pgvector: "Busca semântica",
  migrations: "Estrutura do banco",
  redis: "Cache e limites",
  worker: "Execução dos agentes",
};

function summarize(status: SystemStatus): string {
  const down = status.components.filter(
    (component) => component.status === "down",
  ).length;
  if (down === 0) return "Todos os componentes estão respondendo.";
  return down === 1
    ? "Um componente não está respondendo."
    : `${down} componentes não estão respondendo.`;
}

export function SystemOverview() {
  const { data: status, error, denied } = usePolling(api.systemStatus);
  // Uma leitura antiga nunca deve parecer o estado atual.
  const stale = error !== null;

  if (denied) return <PermissionDenied />;
  return (
    <div className="max-w-4xl">
      <PageHeader title="Estado do sistema">
        <p role="status">
          {stale
            ? "O estado atual é desconhecido."
            : status
              ? summarize(status)
              : "Consultando os componentes…"}
        </p>
      </PageHeader>
      {error ? (
        <div className="mb-6">
          <StaleAlert
            error={error}
            readAt={status ? time.format(new Date(status.checked_at)) : null}
          />
        </div>
      ) : null}
      {status ? (
        <>
          <ul className="divide-y divide-line card">
            {status.components.map((component) => {
              const ok = component.status === "ok";
              return (
                <li
                  key={component.id}
                  className="grid grid-cols-[1fr_auto] gap-x-6 gap-y-1 px-5 py-4 sm:grid-cols-[12rem_1fr_7.5rem] sm:items-baseline"
                >
                  <span className="font-medium">
                    {componentNames[component.id] ?? component.id}
                  </span>
                  <span className="col-start-1 text-[15px] text-muted sm:col-start-2">
                    {component.detail}
                    {component.latency_ms === null
                      ? null
                      : `. Respondeu em ${decimal.format(component.latency_ms)} ms`}
                  </span>
                  <span
                    className={cn(
                      "col-start-2 row-start-1 flex items-center gap-2 text-[15px] sm:col-start-3",
                      stale
                        ? "text-muted"
                        : ok
                          ? "text-success"
                          : "text-danger",
                    )}
                  >
                    <span
                      aria-hidden="true"
                      className={cn(
                        "size-2.5 bg-current",
                        ok ? "rounded-full" : "rotate-45",
                      )}
                    />
                    {stale ? "Desconhecido" : ok ? "Disponível" : "Fora do ar"}
                  </span>
                </li>
              );
            })}
          </ul>
          <p className="mt-3 text-sm text-muted">
            Versão {status.version}, ambiente {status.environment}. Verificado
            às {time.format(new Date(status.checked_at))}.
          </p>
        </>
      ) : error ? null : (
        <Skeleton className="h-64" />
      )}
    </div>
  );
}
