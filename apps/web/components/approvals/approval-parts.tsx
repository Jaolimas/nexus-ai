import {
  Ban,
  CircleAlert,
  CircleCheck,
  CircleHelp,
  CircleSlash,
  LoaderCircle,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { approvalStatusNames, riskNames } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Approval, ApprovalStatus, Risk } from "@/services/api";

export const link = "text-accent underline-offset-4 hover:underline";

const attention = { icon: CircleHelp, className: "text-warning" };
const off = { icon: CircleSlash, className: "text-muted" };
const styles: Record<ApprovalStatus, { icon: LucideIcon; className: string }> =
  {
    pending: attention,
    executing: {
      icon: LoaderCircle,
      className: "text-accent motion-safe:animate-spin",
    },
    executed: { icon: CircleCheck, className: "text-success" },
    failed: { icon: CircleAlert, className: "text-danger" },
    uncertain: { icon: CircleAlert, className: "text-warning" },
    rejected: off,
    expired: off,
    invalidated: { icon: CircleAlert, className: "text-danger" },
    superseded: off,
    cancelled: off,
    blocked: { icon: Ban, className: "text-danger" },
  };

export function ApprovalStatusLabel({ status }: { status: ApprovalStatus }) {
  const { icon: Icon, className } = styles[status];
  return (
    <span className="inline-flex items-center gap-2 text-[15px] whitespace-nowrap">
      <Icon aria-hidden="true" className={cn("size-4.5", className)} />
      {approvalStatusNames[status]}
    </span>
  );
}

const riskTones: Record<Risk, string> = {
  low: "text-muted",
  medium: "text-ink",
  high: "text-warning",
  critical: "text-danger",
};

export function RiskLabel({ risk }: { risk: Risk }) {
  return (
    <span
      className={cn(
        "text-[15px] font-medium whitespace-nowrap",
        riskTones[risk],
      )}
    >
      {riskNames[risk]}
    </span>
  );
}

export function Origin({ item }: { item: Approval }) {
  return (
    <>
      <Link href={`/employees/${item.agent.code}`} className={link}>
        {item.agent.name}
      </Link>
      <Link href={`/tasks/${item.run_id}`} className={link}>
        Ver a tarefa
      </Link>
      {item.mission_id ? (
        <Link href={`/missions/${item.mission_id}`} className={link}>
          Ver a missão
        </Link>
      ) : null}
    </>
  );
}

/** Para onde vai e o que será enviado, exatamente como o executor recebe. */
export function Payload({ item }: { item: Approval }) {
  const rows: [string, string][] =
    item.action_type === "save_file"
      ? [
          ["Arquivo", item.destination],
          ["Pasta", item.route],
        ]
      : item.action_type === "send_message"
        ? [["Canal", item.route]]
        : item.action_type === "send_email"
          ? [
              ["Para", item.destination || "Falta preencher"],
              ["De", item.route],
              ["Assunto", item.subject],
            ]
          : [];
  if (rows.length === 0) return null;
  return (
    <div className="grid grid-cols-1 gap-3">
      <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1.5 text-[15px]">
        {rows.map(([name, value]) => (
          <div key={name} className="contents">
            <dt className="text-muted">{name}</dt>
            <dd className="break-words">{value || "Não configurado"}</dd>
          </div>
        ))}
      </dl>
      <pre
        tabIndex={0}
        role="region"
        aria-label="Conteúdo"
        className="max-h-80 overflow-auto rounded-xl bg-canvas px-4 py-3 font-voice text-base leading-relaxed break-words whitespace-pre-wrap"
      >
        {item.content}
        {item.content_clipped ? "…" : null}
      </pre>
    </div>
  );
}
