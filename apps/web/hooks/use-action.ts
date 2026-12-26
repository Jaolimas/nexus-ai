import { useState } from "react";

/** Envia uma ação uma vez só e guarda o erro para mostrar ao lado do botão que a pediu. */
export function useAction(onDone: () => void) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>) {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await action();
      onDone();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "A ação falhou.");
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, setError, run };
}
