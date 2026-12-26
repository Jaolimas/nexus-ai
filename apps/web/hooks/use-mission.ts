"use client";

import { useCallback, useEffect, useState } from "react";
import { usePolling } from "@/hooks/use-polling";
import { api } from "@/services/api";

/**
 * Relê a missão quando o servidor avisa que algo mudou. A leitura periódica continua, mais
 * espaçada, para o caso de o aviso não chegar.
 */
export function useMission(id: string) {
  const [change, setChange] = useState(0);
  const refresh = useCallback(() => setChange((value) => value + 1), []);

  useEffect(() => {
    const source = new EventSource(`/api/v1/missions/${id}/events`);
    source.onmessage = refresh;
    return () => source.close();
  }, [id, refresh]);

  const read = useCallback(
    (signal: AbortSignal) => api.mission(id, signal),
    // Um novo aviso precisa de uma nova leitura.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [id, change],
  );
  return { ...usePolling(read, 10_000), refresh };
}
