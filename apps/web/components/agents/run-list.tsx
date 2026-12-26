import Link from "next/link";
import { RunStatusLabel } from "@/components/agents/run-status";
import { dateTime, money } from "@/lib/format";
import type { RunSummary } from "@/services/api";

export function RunList({ runs }: { runs: RunSummary[] }) {
  return (
    <ul className="divide-y divide-line card">
      {runs.map((run) => (
        <li key={run.id}>
          <Link
            href={`/tasks/${run.id}`}
            className="grid gap-x-6 gap-y-2 px-5 py-4 transition-colors hover:bg-fill sm:grid-cols-[1fr_auto]"
          >
            <span className="min-w-0">
              <span className="line-clamp-2 font-medium break-words">
                {run.objective}
              </span>
              <span className="mt-1 block text-sm text-muted">
                {run.agent.name},{" "}
                <time dateTime={run.created_at}>
                  {dateTime.format(new Date(run.created_at))}
                </time>
                {run.delegated ? ", delegada por outro agente" : null}
              </span>
            </span>
            <span className="flex items-center gap-4 sm:flex-col sm:items-end sm:gap-1">
              <RunStatusLabel status={run.status} />
              {run.estimated_cost_usd ? (
                <span className="text-sm text-muted tabular-nums">
                  {money(run.estimated_cost_usd)}
                </span>
              ) : null}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
