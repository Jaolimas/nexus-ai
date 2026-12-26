import {
  Ban,
  CircleAlert,
  CircleCheck,
  CircleHelp,
  CircleSlash,
  LoaderCircle,
  type LucideIcon,
} from "lucide-react";
import { runStatusNames } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { RunStatus } from "@/services/api";

const styles: Record<RunStatus, { icon: LucideIcon; className: string }> = {
  running: {
    icon: LoaderCircle,
    className: "text-accent motion-safe:animate-spin",
  },
  completed: { icon: CircleCheck, className: "text-success" },
  needs_review: { icon: CircleHelp, className: "text-warning" },
  blocked: { icon: Ban, className: "text-warning" },
  failed: { icon: CircleAlert, className: "text-danger" },
  cancelled: { icon: CircleSlash, className: "text-muted" },
};

export function RunStatusLabel({ status }: { status: RunStatus }) {
  const { icon: Icon, className } = styles[status];
  return (
    <span className="inline-flex items-center gap-2 text-[15px] whitespace-nowrap">
      <Icon aria-hidden="true" className={cn("size-4.5", className)} />
      {runStatusNames[status]}
    </span>
  );
}
