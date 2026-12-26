import Link from "next/link";
import { count } from "@/lib/format";
import { teamSize, type TreeNode } from "@/lib/organization";
import { cn } from "@/lib/utils";
import { AgentStatusLabel } from "./agent-status";

function Person({
  node,
  prominent = false,
}: {
  node: TreeNode;
  prominent?: boolean;
}) {
  const team = teamSize(node);
  return (
    <span className="block">
      <Link
        href={`/employees/${node.agent.code}`}
        className={cn(
          "font-medium underline-offset-4 hover:underline",
          prominent && "text-lg font-semibold",
        )}
      >
        {node.agent.name}
      </Link>
      <span className="block text-sm text-muted">
        {node.agent.code}
        {team > 0 ? `, ${count(team, "agente", "agentes")} na equipe` : null}
      </span>
    </span>
  );
}

function Branch({ nodes }: { nodes: TreeNode[] }) {
  return (
    <ul className="mt-3 ml-1.5 border-l border-control/60">
      {nodes.map((node) => (
        <li
          key={node.agent.code}
          className="relative py-1.5 pl-5 text-[15px] before:absolute before:top-4 before:left-0 before:w-3 before:border-t before:border-control/60"
        >
          <Person node={node} />
          {node.reports.length > 0 ? <Branch nodes={node.reports} /> : null}
        </li>
      ))}
    </ul>
  );
}

/** O topo ocupa a largura toda; cada subordinado direto abre uma coluna com sua equipe. */
export function OrgTree({ roots }: { roots: TreeNode[] }) {
  return roots.map((root) => (
    <section
      key={root.agent.code}
      aria-label={`Hierarquia de ${root.agent.name}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-4 card px-5 py-4">
        <Person node={root} prominent />
        <AgentStatusLabel status={root.agent.status} />
      </div>
      <ul className="mt-6 gap-6 sm:columns-2 xl:columns-3">
        {root.reports.map((node) => (
          <li
            key={node.agent.code}
            className="mb-6 break-inside-avoid card px-5 py-4"
          >
            <Person node={node} />
            {node.reports.length > 0 ? <Branch nodes={node.reports} /> : null}
          </li>
        ))}
      </ul>
    </section>
  ));
}
