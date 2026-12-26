"use client";

import { useId, useState } from "react";
import {
  Origin,
  Payload,
  RiskLabel,
} from "@/components/approvals/approval-parts";
import { announceDecision } from "@/components/approvals/pending-badge";
import { RevisionForm } from "@/components/approvals/revision-form";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { dateTime } from "@/lib/format";
import { api, type Approval } from "@/services/api";

const verbs: Record<string, string> = {
  save_file: "Aprovar e salvar",
  send_message: "Aprovar e enviar",
  send_email: "Aprovar e enviar",
};

/** Um pedido à espera. `problem` é o que falta configurar para ele poder ser executado. */
export function ApprovalCard({
  item,
  problem = null,
  canDecide = true,
  onDone,
}: {
  item: Approval;
  problem?: string | null;
  canDecide?: boolean;
  onDone: (result: Approval) => void;
}) {
  const id = useId();
  const [editing, setEditing] = useState(false);
  const [comment, setComment] = useState("");
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function decide(action: "approve" | "reject") {
    if (busy) return;
    if (action === "approve" && item.risk === "high" && !accepted) {
      setError("Marque que você leu os motivos do risco alto.");
      return;
    }
    setBusy(action);
    setError(null);
    try {
      const result =
        action === "approve"
          ? await api.approve(item, comment, accepted)
          : await api.reject(item, comment);
      announceDecision();
      onDone(result);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "A decisão falhou.");
      setBusy(null);
    }
  }

  return (
    <li id={item.id} className="scroll-mt-16 card px-5 py-5 sm:px-6">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h3 className="min-w-0 text-xl font-semibold tracking-tight break-words">
          {item.description}
        </h3>
        <RiskLabel risk={item.risk} />
      </div>
      <p className="mt-1 text-[15px] text-muted">
        {item.action_label}. Vence em{" "}
        {dateTime.format(new Date(item.expires_at))}.
        {item.revised ? " Corrigido por você." : null}
      </p>
      {item.risk_reasons.length > 0 ? (
        <ul className="mt-3 grid gap-1 text-warning">
          {item.risk_reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      ) : null}

      <div className="mt-4">
        {editing ? (
          <RevisionForm
            item={item}
            onSaved={onDone}
            onCancel={() => setEditing(false)}
          />
        ) : (
          <Payload item={item} />
        )}
      </div>

      {editing ? null : (
        <>
          <div className="mt-4 grid max-w-[75ch] gap-2 leading-relaxed">
            <p>
              <span className="text-muted">Por que o agente pediu: </span>
              {item.reason}
            </p>
            <p>
              <span className="text-muted">O que acontece: </span>
              {item.consequence}
            </p>
          </div>
          <p className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-[15px]">
            <Origin item={item} />
          </p>
          {problem ? (
            <p className="mt-4 max-w-[75ch] leading-relaxed text-warning">
              Ainda não dá para aprovar. {problem}
            </p>
          ) : null}
          {canDecide ? (
            <div className="mt-5 border-t border-line pt-5">
              <label
                htmlFor={`${id}-comment`}
                className="mb-1.5 block font-medium"
              >
                Justificativa (opcional)
              </label>
              <Input
                id={`${id}-comment`}
                value={comment}
                maxLength={1000}
                onChange={(event) => setComment(event.target.value)}
              />
              {item.risk === "high" && !problem ? (
                <label className="mt-4 flex min-h-10 items-center gap-3">
                  <input
                    type="checkbox"
                    checked={accepted}
                    onChange={(event) => setAccepted(event.target.checked)}
                    className="size-5 shrink-0 accent-accent"
                  />
                  Li os motivos do risco alto e quero continuar.
                </label>
              ) : null}
              {error ? (
                <p role="alert" className="mt-3 text-danger">
                  {error}
                </p>
              ) : null}
              <div className="mt-4 flex flex-wrap gap-3">
                {problem ? null : (
                  <Button
                    variant="primary"
                    aria-disabled={busy !== null}
                    onClick={() => decide("approve")}
                  >
                    {busy === "approve"
                      ? "Executando…"
                      : (verbs[item.action_type] ?? "Aprovar")}
                  </Button>
                )}
                <Button
                  aria-disabled={busy !== null}
                  onClick={() => busy === null && setEditing(true)}
                >
                  Corrigir
                </Button>
                <Button
                  variant="ghost"
                  aria-disabled={busy !== null}
                  onClick={() => decide("reject")}
                >
                  Recusar
                </Button>
              </div>
            </div>
          ) : null}
        </>
      )}
    </li>
  );
}
