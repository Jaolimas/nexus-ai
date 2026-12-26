"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { useAction } from "@/hooks/use-action";

/** Uma ação sem volta pede um segundo clique e diz o que vai acontecer. */
export function ConfirmButton({
  label,
  confirmLabel,
  warning,
  action,
  onDone,
}: {
  label: string;
  confirmLabel: string;
  warning: string;
  action: () => Promise<unknown>;
  onDone: () => void;
}) {
  const [asking, setAsking] = useState(false);
  const { busy, error, run } = useAction(onDone);
  if (!asking)
    return (
      <Button variant="ghost" onClick={() => setAsking(true)}>
        {label}
      </Button>
    );
  return (
    <div className="grid w-full gap-3 rounded-2xl border border-danger/50 p-4">
      <p className="max-w-[65ch] leading-relaxed">{warning}</p>
      <div className="flex flex-wrap gap-3">
        <Button autoFocus aria-disabled={busy} onClick={() => run(action)}>
          {confirmLabel}
        </Button>
        <Button variant="ghost" onClick={() => setAsking(false)}>
          Voltar
        </Button>
      </div>
      {error ? (
        <p role="alert" className="text-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}
