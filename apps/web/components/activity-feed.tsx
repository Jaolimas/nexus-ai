import { actorNames, eventNames } from "@/lib/audit";
import { dateTime } from "@/lib/format";
import type { AuditEntry } from "@/services/api";

export function ActivityFeed({ entries }: { entries: AuditEntry[] }) {
  if (entries.length === 0)
    return <p className="text-muted">Nada registrado ainda.</p>;
  return (
    <ol className="divide-y divide-line">
      {entries.map((entry) => (
        <li key={entry.id} className="py-3 text-[15px] first:pt-0">
          {eventNames[entry.event_type] ?? entry.event_type}
          <span className="block text-sm text-muted">
            {entry.actor_name ?? actorNames[entry.actor_type]},{" "}
            <time dateTime={entry.created_at}>
              {dateTime.format(new Date(entry.created_at))}
            </time>
          </span>
        </li>
      ))}
    </ol>
  );
}
