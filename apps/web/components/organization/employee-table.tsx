import Link from "next/link";
import type { AgentSummary } from "@/services/api";
import { AgentStatusLabel } from "./agent-status";

const heading = "px-4 py-3 text-left font-medium";

export function EmployeeTable({ agents }: { agents: AgentSummary[] }) {
  return (
    <div className="card">
      <table className="w-full table-fixed text-[15px]">
        <thead className="border-b border-line text-muted">
          <tr>
            <th scope="col" className={heading}>
              Funcionário
            </th>
            <th scope="col" className={`${heading} hidden w-36 md:table-cell`}>
              Departamento
            </th>
            <th scope="col" className={`${heading} hidden w-48 xl:table-cell`}>
              Superior
            </th>
            <th scope="col" className={`${heading} w-32`}>
              Situação
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {agents.map((agent) => (
            <tr
              key={agent.code}
              className="relative align-top transition-colors hover:bg-fill"
            >
              <td className="px-4 py-3">
                <Link
                  href={`/employees/${agent.code}`}
                  className="font-medium after:absolute after:inset-0"
                >
                  {agent.name}
                </Link>
                <span className="ml-2.5 whitespace-nowrap text-muted">
                  {agent.code}
                </span>
                <p className="mt-0.5 text-muted">{agent.mission}</p>
              </td>
              <td className="hidden px-4 py-3 md:table-cell">
                {agent.department.name}
              </td>
              <td className="hidden px-4 py-3 xl:table-cell">
                {agent.manager?.name ?? "Topo da hierarquia"}
              </td>
              <td className="px-4 py-3">
                <AgentStatusLabel status={agent.status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
