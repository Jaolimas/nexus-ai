"use client";

import Link from "next/link";
import { Tooltip } from "radix-ui";
import { count, statusNames } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { AgentStatus, Department } from "@/services/api";
import { AgentStatusLabel, seatStyles } from "./agent-status";

const statuses: AgentStatus[] = ["active", "paused", "planned"];

/** O quadro inteiro da empresa: cada forma é um funcionário e leva ao perfil dele. */
export function CorporationBoard({
  departments,
}: {
  departments: Department[];
}) {
  return (
    <Tooltip.Provider delayDuration={150}>
      <ul className="grid gap-1">
        {departments.map((department) => {
          const active = department.agents.filter(
            (agent) => agent.status === "active",
          ).length;
          return (
            <li
              key={department.code}
              className="grid grid-cols-[1fr_auto] items-center gap-x-4 py-1.5 sm:grid-cols-[8rem_1fr_auto]"
            >
              <Link
                href={`/departments/${department.code}`}
                className="text-[15px] underline-offset-4 hover:underline"
              >
                {department.name}
              </Link>
              <ul className="order-last col-span-2 mt-1.5 flex gap-1.5 sm:order-none sm:col-span-1 sm:mt-0">
                {department.agents.map((agent) => (
                  <li key={agent.code}>
                    <Tooltip.Root>
                      <Tooltip.Trigger asChild>
                        <Link
                          href={`/employees/${agent.code}`}
                          aria-label={`${agent.name}, ${statusNames[agent.status].toLowerCase()}`}
                          className={cn(
                            "block size-9 rounded-[11px] border transition-transform motion-safe:hover:scale-110",
                            seatStyles[agent.status],
                          )}
                        />
                      </Tooltip.Trigger>
                      <Tooltip.Portal>
                        <Tooltip.Content
                          sideOffset={6}
                          className="glass glass-thick z-50 rounded-2xl px-4 py-2.5 text-sm"
                        >
                          <span className="block font-medium">
                            {agent.name}
                          </span>
                          <span className="text-muted">
                            {agent.code},{" "}
                            {statusNames[agent.status].toLowerCase()}
                          </span>
                        </Tooltip.Content>
                      </Tooltip.Portal>
                    </Tooltip.Root>
                  </li>
                ))}
              </ul>
              <span className="text-right text-[15px] text-muted">
                {active} de {count(department.agents.length, "ativo", "ativos")}
              </span>
            </li>
          );
        })}
      </ul>
      <ul
        className="mt-5 flex flex-wrap gap-x-6 gap-y-2 text-muted"
        aria-label="Legenda"
      >
        {statuses.map((status) => (
          <li key={status}>
            <AgentStatusLabel status={status} />
          </li>
        ))}
      </ul>
    </Tooltip.Provider>
  );
}
