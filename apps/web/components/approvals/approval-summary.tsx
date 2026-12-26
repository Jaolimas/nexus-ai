"use client";

import Link from "next/link";
import { useState } from "react";
import {
  ApprovalStatusLabel,
  link,
  Origin,
  Payload,
  RiskLabel,
} from "@/components/approvals/approval-parts";
import { RevisionForm } from "@/components/approvals/revision-form";
import { Button } from "@/components/ui/button";
import { dateTime } from "@/lib/format";
import { api, type Approval } from "@/services/api";

const redoable = new Set(["expired", "failed", "invalidated"]);

/** Uma linha do histórico. Com `onRevised`, um pedido que não valeu pode ser refeito. */
export function ApprovalSummary({
  item,
  onRevised,
}: {
  item: Approval;
  onRevised?: (fresh: Approval) => void;
}) {
  const [full, setFull] = useState<Approval | null>(null);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const shown = full ? { ...item, content: full.content } : item;
  const clipped = item.content_clipped && !full;

  async function load(edit: boolean) {
    setError(null);
    try {
      if (clipped) setFull(await api.approval(item.id));
      setEditing(edit);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Não foi possível abrir.",
      );
    }
  }

  return (
    <li id={item.id} className="scroll-mt-16 px-5 py-4 target:bg-fill">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h3 className="min-w-0 font-medium break-words">{item.description}</h3>
        <ApprovalStatusLabel status={item.status} />
      </div>
      {item.outcome ? (
        <p className="mt-1 max-w-[75ch] leading-relaxed break-words">
          {item.outcome}
        </p>
      ) : null}
      {item.decided_by && item.decided_at ? (
        <p className="mt-1 text-[15px] text-muted">
          {item.status === "rejected" ? "Recusada" : "Aprovada"} por{" "}
          {item.decided_by} em {dateTime.format(new Date(item.decided_at))}
          {item.comment ? `: ${item.comment}` : null}
        </p>
      ) : null}
      {item.status === "pending" ? (
        <Link
          href={`/approvals#${item.id}`}
          className={`mt-1 inline-block text-[15px] ${link}`}
        >
          Decidir na Central de Aprovações
        </Link>
      ) : null}
      <details className="mt-2">
        <summary className="cursor-pointer text-[15px] text-muted hover:text-ink">
          O que foi pedido
        </summary>
        <div className="mt-3 grid grid-cols-1 gap-3">
          {editing && onRevised ? (
            <RevisionForm
              item={shown}
              onSaved={(fresh) => {
                setEditing(false);
                onRevised(fresh);
              }}
              onCancel={() => setEditing(false)}
            />
          ) : (
            <>
              <p className="flex flex-wrap gap-x-6 gap-y-1 text-[15px]">
                <span>{item.action_label}</span>
                <RiskLabel risk={item.risk} />
                <Origin item={item} />
              </p>
              <Payload item={{ ...shown, content_clipped: clipped }} />
              <p className="max-w-[75ch] leading-relaxed text-muted">
                {item.reason}
              </p>
              {error ? (
                <p role="alert" className="text-danger">
                  {error}
                </p>
              ) : null}
              <div className="flex flex-wrap gap-3">
                {clipped ? (
                  <Button onClick={() => load(false)}>Ver texto inteiro</Button>
                ) : null}
                {onRevised && redoable.has(item.status) ? (
                  <Button onClick={() => load(true)}>Refazer pedido</Button>
                ) : null}
              </div>
            </>
          )}
        </div>
      </details>
    </li>
  );
}
