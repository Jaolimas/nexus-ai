import type { Metadata } from "next";
import Link from "next/link";
import { AuditFilters } from "@/components/audit/audit-filters";
import { buttonStyles } from "@/components/ui/button";
import { Message, PermissionDenied } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { actorNames, entities, eventNames } from "@/lib/audit";
import { dateTime } from "@/lib/format";
import type { AuditPage as Page, MissionList } from "@/services/api";
import { load } from "@/services/server-api";

export const metadata: Metadata = { title: "Auditoria" };

const names = ["actor", "event", "entity", "mission", "from", "to"] as const;
type Name = (typeof names)[number];

/** O dia escolhido, no horário de Brasília. `next` devolve o começo do dia seguinte. */
function day(value: string, next = false) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const moment = new Date(`${value}T00:00:00-03:00`);
  if (Number.isNaN(moment.getTime())) return null;
  return new Date(moment.getTime() + (next ? 86_400_000 : 0)).toISOString();
}

export default async function AuditPage({ searchParams }: PageProps<"/audit">) {
  const given = await searchParams;
  const one = (name: string) =>
    typeof given[name] === "string" ? given[name] : "";
  const values = Object.fromEntries(
    names.map((name) => [name, one(name)]),
  ) as Record<Name, string>;
  const filters: Record<string, string | null> = {
    actor_type: values.actor in actorNames ? values.actor : null,
    event_type: values.event,
    entity_type: values.entity,
    mission_id: /^[0-9a-f-]{36}$/i.test(values.mission) ? values.mission : null,
    since: day(values.from),
    until: day(values.to, true),
    cursor: one("cursor"),
  };
  const query = new URLSearchParams({ limit: "50" });
  for (const [name, value] of Object.entries(filters))
    if (value) query.set(name, value);
  const [page, missions] = await Promise.all([
    load<Page>(`/audit-logs?${query}`),
    load<MissionList>("/missions?limit=100"),
  ]);
  if (!page) return <PermissionDenied />;
  const older = new URLSearchParams(
    Object.entries(values).filter(([, value]) => value),
  );
  if (page.next_cursor) older.set("cursor", page.next_cursor);
  return (
    <div className="max-w-4xl">
      <PageHeader title="Auditoria">
        Tudo o que pessoas, agentes e o próprio sistema fizeram. Os registros
        não podem ser alterados nem apagados.
      </PageHeader>
      <AuditFilters
        key={JSON.stringify(values)}
        values={values}
        missions={missions?.items ?? []}
      />
      {page.items.length === 0 ? (
        <Message title="Nenhum registro com estes filtros">
          Aumente o período ou retire um dos filtros.
        </Message>
      ) : (
        <ol className="divide-y divide-line card">
          {page.items.map((entry) => {
            const entity = entry.entity_type
              ? entities[entry.entity_type]
              : undefined;
            const details = Object.entries(entry.details);
            return (
              <li key={entry.id} className="px-5 py-3.5 text-[15px]">
                <div className="flex flex-wrap items-baseline justify-between gap-x-6">
                  <span>
                    {eventNames[entry.event_type] ?? entry.event_type}
                  </span>
                  <time
                    dateTime={entry.created_at}
                    className="text-sm text-muted"
                  >
                    {dateTime.format(new Date(entry.created_at))}
                  </time>
                </div>
                <div className="mt-0.5 flex flex-wrap items-baseline gap-x-4 text-sm text-muted">
                  <span>
                    {entry.actor_name ?? actorNames[entry.actor_type]}
                  </span>
                  {entity?.href && entry.entity_id ? (
                    <Link
                      href={`${entity.href}/${entry.entity_id}`}
                      className="text-accent underline-offset-4 hover:underline"
                    >
                      Abrir {entity.name.toLowerCase()}
                    </Link>
                  ) : null}
                </div>
                {details.length > 0 ? (
                  <details className="mt-1 text-sm">
                    <summary className="cursor-pointer text-muted">
                      Detalhes
                    </summary>
                    <pre className="mt-2 break-words whitespace-pre-wrap">
                      {JSON.stringify(entry.details, null, 2)}
                    </pre>
                  </details>
                ) : null}
              </li>
            );
          })}
        </ol>
      )}
      {page.next_cursor ? (
        <Link
          href={`/audit?${older}`}
          className={buttonStyles("secondary", "mt-6")}
        >
          Ver registros anteriores
        </Link>
      ) : null}
    </div>
  );
}
