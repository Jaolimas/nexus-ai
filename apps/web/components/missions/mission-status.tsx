import {
  Ban,
  CircleAlert,
  CircleCheck,
  CircleDashed,
  CircleHelp,
  CirclePause,
  CircleSlash,
  LoaderCircle,
  type LucideIcon,
} from "lucide-react";
import { missionStatusNames, taskStatusNames } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { MissionStatus, MissionTaskStatus } from "@/services/api";

type Style = { icon: LucideIcon; className: string };
const working: Style = {
  icon: LoaderCircle,
  className: "text-accent motion-safe:animate-spin",
};
const done: Style = { icon: CircleCheck, className: "text-success" };
const failed: Style = { icon: CircleAlert, className: "text-danger" };
const off: Style = { icon: CircleSlash, className: "text-muted" };

const missionStyles: Record<MissionStatus, Style> = {
  planning: working,
  awaiting_approval: { icon: CircleHelp, className: "text-warning" },
  awaiting_actions: { icon: CircleHelp, className: "text-warning" },
  running: working,
  interrupted: { icon: CirclePause, className: "text-warning" },
  completed: done,
  partial: { icon: CircleAlert, className: "text-warning" },
  failed,
  cancelled: off,
};

const taskStyles: Record<MissionTaskStatus, Style> = {
  pending: { icon: CircleDashed, className: "text-muted" },
  running: working,
  in_review: working,
  completed: done,
  failed,
  skipped: { icon: Ban, className: "text-muted" },
  cancelled: off,
};

function Label({
  style: { icon: Icon, className },
  text,
}: {
  style: Style;
  text: string;
}) {
  return (
    <span className="inline-flex items-center gap-2 text-[15px] whitespace-nowrap">
      <Icon aria-hidden="true" className={cn("size-4.5", className)} />
      {text}
    </span>
  );
}

export function MissionStatusLabel({ status }: { status: MissionStatus }) {
  return (
    <Label style={missionStyles[status]} text={missionStatusNames[status]} />
  );
}

/** Com a missão parada, nada está de fato em andamento. */
export function TaskStatusLabel({
  status,
  paused,
}: {
  status: MissionTaskStatus;
  paused: boolean;
}) {
  if (paused && (status === "running" || status === "in_review")) {
    return <Label style={missionStyles.interrupted} text="Parada" />;
  }
  return <Label style={taskStyles[status]} text={taskStatusNames[status]} />;
}
