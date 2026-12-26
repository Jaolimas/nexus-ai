"use client";

import { useCallback, useState } from "react";
import { Section } from "@/components/agents/result-view";
import { ApprovalCard } from "@/components/approvals/approval-card";
import { ApprovalStatusLabel } from "@/components/approvals/approval-parts";
import { ApprovalSummary } from "@/components/approvals/approval-summary";
import { Button } from "@/components/ui/button";
import { Message, PermissionDenied, StaleAlert } from "@/components/ui/message";
import { Skeleton } from "@/components/ui/skeleton";
import { usePolling } from "@/hooks/use-polling";
import { api, type Approval, type ApprovalPolicy } from "@/services/api";

export function ApprovalCenter({
  canDecide,
  canManage,
}: {
  canDecide: boolean;
  canManage: boolean;
}) {
  const [change, setChange] = useState(0);
  const [last, setLast] = useState<Approval | null>(null);
  const read = useCallback(
    (signal: AbortSignal) => api.approvals(signal),
    // Uma decisão precisa de uma nova leitura.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [change],
  );
  const { data, error, denied } = usePolling(read, 5000);
  const refresh = () => setChange((value) => value + 1);
  function done(result: Approval) {
    setLast(result);
    refresh();
  }

  if (denied) return <PermissionDenied />;
  if (!data)
    return error ? (
      <Message title="Não foi possível abrir as aprovações">{error}</Message>
    ) : (
      <Skeleton className="h-96" />
    );
  const problemOf = (item: Approval) => {
    const policy = data.policies.find(
      ({ action_type }) => action_type === item.action_type,
    );
    if (!policy?.enabled)
      return "Este tipo de ação está desligado. Ligue-o abaixo.";
    if (policy.problem) return policy.problem;
    // O caminho faz parte do que é aprovado: se mudou, o pedido é outro.
    return policy.route === item.route
      ? null
      : "A configuração do envio mudou depois do pedido. Use Corrigir para gerar outro.";
  };
  return (
    <div className="grid grid-cols-1 gap-10">
      {error ? <StaleAlert error={error} readAt={null} /> : null}
      <div role="status" className={last ? undefined : "sr-only"}>
        {last ? (
          <div className="card px-5 py-4">
            <ApprovalStatusLabel status={last.status} />
            <p className="mt-1 max-w-[75ch] leading-relaxed break-words">
              {last.status === "pending"
                ? "Correção salva. O novo pedido está abaixo."
                : (last.outcome ?? last.description)}
            </p>
          </div>
        ) : null}
      </div>
      {data.pending.length > 0 ? (
        <Section title="Esperam a sua decisão">
          <ul className="grid grid-cols-1 gap-4">
            {data.pending.map((item) => (
              <ApprovalCard
                key={item.id}
                item={item}
                problem={problemOf(item)}
                canDecide={canDecide}
                onDone={done}
              />
            ))}
          </ul>
        </Section>
      ) : (
        <Message title="Nada espera a sua decisão">
          Quando um agente precisar salvar um arquivo ou enviar algo, o pedido
          aparece aqui com o conteúdo exato.
        </Message>
      )}
      <Section title="O que os agentes podem pedir">
        <ul className="divide-y divide-line card">
          {data.policies.map((policy) => (
            <PolicyRow
              key={policy.action_type}
              policy={policy}
              canManage={canManage}
              onChange={refresh}
            />
          ))}
        </ul>
        <p className="mt-4 max-w-[75ch] leading-relaxed text-muted">
          Sempre bloqueados, mesmo com aprovação:{" "}
          {data.always_blocked.join(", ").toLowerCase()}.
        </p>
      </Section>
      {data.history.length > 0 ? (
        <Section title="Histórico">
          <ul className="divide-y divide-line card">
            {data.history.map((item) => (
              <ApprovalSummary
                key={item.id}
                item={item}
                onRevised={canDecide ? done : undefined}
              />
            ))}
          </ul>
        </Section>
      ) : null}
    </div>
  );
}

function PolicyRow({
  policy,
  canManage,
  onChange,
}: {
  policy: ApprovalPolicy;
  canManage: boolean;
  onChange: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function toggle() {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.setApprovalPolicy(policy.action_type, !policy.enabled);
      onChange();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "A mudança falhou.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 px-5 py-4">
      <div className="min-w-0 flex-1 basis-64">
        <h3 className="font-medium">{policy.label}</h3>
        <p className="text-[15px] break-words text-muted">
          {!policy.enabled ? (
            <span className="text-warning">Desligado</span>
          ) : policy.problem ? (
            <span className="text-warning">{policy.problem}</span>
          ) : (
            `Pronto: ${policy.route}`
          )}
        </p>
        {error ? (
          <p role="alert" className="text-danger">
            {error}
          </p>
        ) : null}
      </div>
      {canManage ? (
        <Button
          variant="ghost"
          onClick={toggle}
          aria-disabled={busy}
          aria-label={`${policy.enabled ? "Desligar" : "Ligar"} ${policy.label}`}
        >
          {policy.enabled ? "Desligar" : "Ligar"}
        </Button>
      ) : null}
    </li>
  );
}
