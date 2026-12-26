"use client";

import Link from "next/link";
import { RunList } from "@/components/agents/run-list";
import { buttonStyles } from "@/components/ui/button";
import { Message, PermissionDenied, StaleAlert } from "@/components/ui/message";
import { Skeleton } from "@/components/ui/skeleton";
import { usePolling } from "@/hooks/use-polling";
import { api } from "@/services/api";

export function TaskBoard() {
  const { data: runs, error, denied } = usePolling(api.runs, 5000);
  if (denied) return <PermissionDenied />;
  return (
    <div className="grid grid-cols-1 gap-6">
      {error ? <StaleAlert error={error} readAt={null} /> : null}
      {runs === null && !error ? <Skeleton className="h-64" /> : null}
      {runs?.length === 0 ? (
        <Message
          title="Nenhuma tarefa ainda"
          action={
            <Link
              href="/employees/EXEC-001"
              className={buttonStyles("primary")}
            >
              Abrir o CEO
            </Link>
          }
        >
          Escolha um agente em atividade, descreva o que você precisa e
          acompanhe o resultado aqui.
        </Message>
      ) : null}
      {runs && runs.length > 0 ? <RunList runs={runs} /> : null}
    </div>
  );
}
