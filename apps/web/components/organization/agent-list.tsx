import Link from "next/link";
import { roleNames } from "@/lib/format";
import type { AgentRef } from "@/services/api";
import { AgentStatusLabel } from "./agent-status";

export function AgentList({ agents }: { agents: AgentRef[] }) {
  return (
    <ul className="card divide-y divide-line">
      {agents.map((agent) => (
        <li
          key={agent.code}
          className="relative grid grid-cols-[1fr_auto] items-center gap-x-6 px-5 py-3.5 transition-colors hover:bg-fill"
        >
          <span className="min-w-0">
            <Link
              href={`/employees/${agent.code}`}
              className="font-medium after:absolute after:inset-0"
            >
              {agent.name}
            </Link>
            <span className="block text-[15px] text-muted">
              {agent.code}, {roleNames[agent.role].toLowerCase()}
            </span>
          </span>
          <AgentStatusLabel status={agent.status} />
        </li>
      ))}
    </ul>
  );
}
