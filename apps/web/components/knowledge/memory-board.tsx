"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { MemoryForm } from "@/components/knowledge/memory-form";
import { Button } from "@/components/ui/button";
import { ConfirmButton } from "@/components/ui/confirm";
import { Message, PermissionDenied, StaleAlert } from "@/components/ui/message";
import { Skeleton } from "@/components/ui/skeleton";
import { useAction } from "@/hooks/use-action";
import { usePolling } from "@/hooks/use-polling";
import { dateTime, memoryKindNames } from "@/lib/format";
import {
  api,
  type AgentRef,
  type Department,
  type Memory,
} from "@/services/api";

type Targets = { departments: Department[]; agents: AgentRef[] };

const heading = "mb-4 text-xl font-semibold tracking-tight";

export function MemoryBoard(targets: Targets) {
  const [version, setVersion] = useState(0);
  const refresh = useCallback(() => setVersion((value) => value + 1), []);
  const [writing, setWriting] = useState(false);
  const read = useCallback(
    (signal: AbortSignal) => api.memories(signal),
    // Uma decisão pede uma leitura nova.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [version],
  );
  const { data, error, denied } = usePolling(read, 15_000);
  if (denied) return <PermissionDenied />;
  if (!data)
    return error ? (
      <Message title="Não foi possível ler a memória">{error}</Message>
    ) : (
      <Skeleton className="h-96" />
    );
  const proposed = data.items.filter(({ status }) => status === "proposed");
  const active = data.items.filter(({ status }) => status === "active");
  const list = (items: Memory[]) => (
    <ul className="divide-y divide-line card">
      {items.map((item) => (
        <Item
          key={item.id}
          item={item}
          canManage={data.can_manage}
          targets={targets}
          onDone={refresh}
        />
      ))}
    </ul>
  );
  return (
    <div className="grid grid-cols-1 gap-10">
      {error ? <StaleAlert error={error} readAt={null} /> : null}
      {proposed.length > 0 ? (
        <section>
          <h2 className={heading}>Sugestões à espera da sua validação</h2>
          {list(proposed)}
        </section>
      ) : null}
      {data.can_manage ? (
        writing ? (
          <section className="card px-6 py-5">
            <h2 className={heading}>Nova memória</h2>
            <MemoryForm
              {...targets}
              submit={api.addMemory}
              onDone={() => {
                setWriting(false);
                refresh();
              }}
              onCancel={() => setWriting(false)}
            />
          </section>
        ) : (
          <div>
            <Button onClick={() => setWriting(true)}>Escrever memória</Button>
          </div>
        )
      ) : null}
      {active.length > 0 ? (
        <section>
          <h2 className={heading}>Em uso</h2>
          {list(active)}
        </section>
      ) : (
        <Message title="Nenhuma memória em uso">
          Registre uma preferência ou decisão que valha para várias tarefas, por
          exemplo: relatórios em até uma página.
        </Message>
      )}
    </div>
  );
}

const owner = (item: Memory) =>
  item.agent
    ? `Só ${item.agent.name}`
    : item.department
      ? `Departamento: ${item.department}`
      : "Toda a empresa";

function Item({
  item,
  canManage,
  targets,
  onDone,
}: {
  item: Memory;
  canManage: boolean;
  targets: Targets;
  onDone: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const { busy, error, run } = useAction(onDone);
  const origin = item.mission_id
    ? `/missions/${item.mission_id}`
    : item.run_id
      ? `/tasks/${item.run_id}`
      : null;
  const expired = item.expires_at && new Date(item.expires_at) < new Date();
  if (editing)
    return (
      <li className="px-5 py-5">
        <MemoryForm
          {...targets}
          initial={item}
          submit={(fields) => api.correctMemory(item.id, fields)}
          onDone={onDone}
          onCancel={() => setEditing(false)}
        />
      </li>
    );
  return (
    <li className="px-5 py-4">
      <p className="max-w-[75ch] leading-relaxed break-words">{item.content}</p>
      <p className="mt-1.5 text-[15px]">
        {memoryKindNames[item.kind]}. {owner(item)}.
        {expired ? <span className="ml-3 text-warning">Vencida</span> : null}
      </p>
      <p className="mt-1 max-w-[75ch] text-sm leading-relaxed text-muted">
        {item.proposed_by
          ? `Sugerida por ${item.proposed_by.name}`
          : `Escrita por ${item.decided_by}`}
        {item.corrected ? ", corrigida" : null}. Motivo: {item.reason}
        {item.proposed_by && item.decided_by && item.decided_at
          ? ` Aprovada por ${item.decided_by} em ${dateTime.format(new Date(item.decided_at))}.`
          : null}
        {item.expires_at && !expired
          ? ` Vale até ${dateTime.format(new Date(item.expires_at))}.`
          : null}
      </p>
      {origin ? (
        <Link
          href={origin}
          className="mt-1.5 inline-block text-sm text-accent underline-offset-4 hover:underline"
        >
          Ver de onde veio
        </Link>
      ) : null}
      {canManage ? (
        <div className="mt-3 flex flex-wrap gap-3">
          {item.status === "proposed" ? (
            <>
              <Button
                variant="primary"
                aria-disabled={busy}
                onClick={() => run(() => api.decideMemory(item.id, true))}
              >
                Aprovar
              </Button>
              <Button onClick={() => setEditing(true)}>Corrigir</Button>
              <Button
                variant="ghost"
                aria-disabled={busy}
                onClick={() => run(() => api.decideMemory(item.id, false))}
              >
                Recusar
              </Button>
            </>
          ) : (
            <>
              <Button onClick={() => setEditing(true)}>Corrigir</Button>
              <ConfirmButton
                label="Apagar"
                confirmLabel="Apagar agora"
                warning="Os agentes deixam de usar esta memória, e o texto some também das tarefas antigas. Não dá para desfazer."
                action={() => api.deleteMemory(item.id)}
                onDone={onDone}
              />
            </>
          )}
        </div>
      ) : null}
      {error ? (
        <p role="alert" className="mt-3 text-danger">
          {error}
        </p>
      ) : null}
    </li>
  );
}
