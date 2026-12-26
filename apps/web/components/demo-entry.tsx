"use client";

import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { useAction } from "@/hooks/use-action";
import { api } from "@/services/api";

export function DemoEntry() {
  const router = useRouter();
  const { busy, error, run } = useAction(() => {
    router.replace("/dashboard");
    router.refresh();
  });
  return (
    <div className="grid gap-5">
      <Button
        variant="primary"
        className="min-h-11"
        aria-disabled={busy}
        onClick={() => run(api.openDemo)}
      >
        {busy ? "Abrindo…" : "Abrir demonstração"}
      </Button>
      <p role="alert" className="text-[15px] text-danger empty:hidden">
        {error}
      </p>
    </div>
  );
}
