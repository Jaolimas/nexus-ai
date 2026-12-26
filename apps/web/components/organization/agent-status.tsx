import { statusNames } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { AgentStatus } from "@/services/api";

/** Forma e cor mudam juntas, para a situação não depender só da cor. */
export const seatStyles: Record<AgentStatus, string> = {
  active: "border-clay bg-clay",
  paused:
    "border-control bg-[repeating-linear-gradient(135deg,var(--color-control)_0_3px,transparent_3px_6px)]",
  planned: "border-dashed border-control",
};

export function AgentStatusLabel({ status }: { status: AgentStatus }) {
  return (
    <span className="inline-flex items-center gap-2 text-[15px] whitespace-nowrap">
      <span
        aria-hidden="true"
        className={cn("size-4 rounded-[5px] border", seatStyles[status])}
      />
      {statusNames[status]}
    </span>
  );
}
