"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError } from "@/services/api";

type Polled<T> = { data: T | null; error: string | null; denied: boolean };

/**
 * Relê os dados periodicamente. Em caso de falha mantém a última leitura e informa o erro,
 * para a tela avisar que os dados estão desatualizados. `read` precisa ser estável.
 */
export function usePolling<T>(
  read: (signal: AbortSignal) => Promise<T>,
  intervalMs = 10_000,
) {
  const router = useRouter();
  const [state, setState] = useState<Polled<T>>({
    data: null,
    error: null,
    denied: false,
  });

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;

    async function refresh() {
      try {
        const data = await read(controller.signal);
        if (controller.signal.aborted) return;
        setState({ data, error: null, denied: false });
      } catch (cause) {
        if (controller.signal.aborted) return;
        const status = cause instanceof ApiError ? cause.status : 0;
        if (status === 401) {
          router.replace("/login");
          return;
        }
        if (status === 403) {
          setState({ data: null, error: null, denied: true });
          return;
        }
        const error =
          cause instanceof Error ? cause.message : "A leitura falhou.";
        setState((previous) => ({ ...previous, error }));
      }
      timer = setTimeout(refresh, intervalMs);
    }

    void refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [read, intervalMs, router]);

  return state;
}
