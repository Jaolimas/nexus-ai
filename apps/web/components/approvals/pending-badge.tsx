"use client";

import { useCallback, useEffect, useState } from "react";
import { usePolling } from "@/hooks/use-polling";
import { count } from "@/lib/format";
import { api } from "@/services/api";

const CHANGED = "nexus:approvals-changed";

/** Avisa o menu na hora, sem esperar a próxima leitura. */
export const announceDecision = () => window.dispatchEvent(new Event(CHANGED));

/** Quantas ações esperam decisão. Some quando não há nenhuma ou não há permissão. */
export function PendingBadge() {
  const [change, setChange] = useState(0);
  useEffect(() => {
    const refresh = () => setChange((value) => value + 1);
    window.addEventListener(CHANGED, refresh);
    return () => window.removeEventListener(CHANGED, refresh);
  }, []);
  const read = useCallback(
    (signal: AbortSignal) => api.approvalCount(signal),
    // Uma decisão precisa de uma nova leitura.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [change],
  );
  const { data } = usePolling(read, 15_000);
  if (!data?.pending) return null;
  return (
    <span className="ml-auto rounded-full bg-warning px-2 text-sm font-semibold text-canvas tabular-nums">
      <span aria-hidden="true">{data.pending}</span>
      <span className="sr-only">
        {count(data.pending, "ação pendente", "ações pendentes")}
      </span>
    </span>
  );
}
