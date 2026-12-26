"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { ActivityFeed } from "@/components/activity-feed";
import { MissionStatusLabel } from "@/components/missions/mission-status";
import { CorporationBoard } from "@/components/organization/corporation-board";
import { PermissionDenied, StaleAlert } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { usePolling } from "@/hooks/use-polling";
import { count, time } from "@/lib/format";
import { api, type Dashboard } from "@/services/api";

function headline(dashboard: Dashboard): string {
  const agents = dashboard.departments.flatMap(
    (department) => department.agents,
  );
  const active = agents.filter((agent) => agent.status === "active").length;
  if (active === 0) {
    return `Sua corporação tem ${agents.length} cargos definidos e ainda nenhum agente em atividade.`;
  }
  return `${count(active, "agente está", "agentes estão")} em atividade, de ${agents.length} cargos.`;
}

function Panel({
  title,
  href,
  link,
  children,
}: {
  title: string;
  href?: string;
  link?: string;
  children: ReactNode;
}) {
  return (
    <section className="card px-5 py-5 sm:px-6">
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 className="text-xl font-semibold tracking-tight">{title}</h2>
        {href ? (
          <Link
            href={href}
            className="text-[15px] text-accent underline-offset-4 hover:underline"
          >
            {link}
          </Link>
        ) : null}
      </div>
      {children}
    </section>
  );
}

function SystemSummary({
  dashboard,
  stale,
}: {
  dashboard: Dashboard;
  stale: boolean;
}) {
  if (dashboard.components === null) {
    return (
      <p className="text-muted">
        Seu papel não permite ver o estado do sistema.
      </p>
    );
  }
  if (stale) return <p className="text-muted">Desconhecido no momento.</p>;
  const down = dashboard.components.filter(
    (component) => component.status === "down",
  ).length;
  return down === 0 ? (
    <p className="text-success">
      {count(
        dashboard.components.length,
        "componente disponível",
        "componentes disponíveis",
      )}
    </p>
  ) : (
    <p className="text-danger">
      {count(down, "componente fora do ar", "componentes fora do ar")}
    </p>
  );
}

export function DashboardOverview({ children }: { children?: ReactNode }) {
  const { data, error, denied } = usePolling(api.dashboard);

  if (denied) return <PermissionDenied />;
  return (
    <>
      <PageHeader title="Dashboard">
        <p role="status">
          {data
            ? headline(data)
            : error
              ? null
              : "Reunindo os dados da empresa…"}
        </p>
      </PageHeader>
      {error ? (
        <div className="mb-6">
          <StaleAlert
            error={error}
            readAt={data ? time.format(new Date(data.generated_at)) : null}
          />
        </div>
      ) : null}
      {children}
      {data ? (
        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
          <Panel
            title="Quadro da corporação"
            href="/employees"
            link="Ver funcionários"
          >
            <CorporationBoard departments={data.departments} />
          </Panel>
          <div className="grid gap-6">
            {data.pending_approvals !== null ? (
              <Panel
                title="Aprovações"
                href="/approvals"
                link="Abrir a central"
              >
                {data.pending_approvals > 0 ? (
                  <p className="text-warning">
                    {count(
                      data.pending_approvals,
                      "ação espera a sua decisão",
                      "ações esperam a sua decisão",
                    )}
                  </p>
                ) : (
                  <p className="text-muted">Nada espera a sua decisão.</p>
                )}
              </Panel>
            ) : null}
            {data.missions ? (
              <Panel title="Missões" href="/missions" link="Ver missões">
                {data.missions.length > 0 ? (
                  <ul className="grid gap-4">
                    {data.missions.map((mission) => (
                      <li key={mission.id}>
                        <Link
                          href={`/missions/${mission.id}`}
                          className="font-medium break-words underline-offset-4 hover:underline"
                        >
                          {mission.title}
                        </Link>
                        <span className="mt-1 block">
                          <MissionStatusLabel status={mission.status} />
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-muted">Nenhuma missão criada ainda.</p>
                )}
              </Panel>
            ) : null}
            <Panel title="Sistema" href="/system" link="Ver detalhes">
              <SystemSummary dashboard={data} stale={error !== null} />
            </Panel>
            <Panel title="Atividade recente">
              {data.recent_activity ? (
                <ActivityFeed entries={data.recent_activity} />
              ) : (
                <p className="text-muted">
                  Seu papel não permite ver a auditoria.
                </p>
              )}
            </Panel>
          </div>
        </div>
      ) : error ? null : (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
          <Skeleton className="h-[34rem]" />
          <Skeleton className="h-80" />
        </div>
      )}
    </>
  );
}
