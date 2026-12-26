"use client";

import { Button } from "@/components/ui/button";
import { Message } from "@/components/ui/message";

export default function WorkspaceError({ retry }: { retry: () => void }) {
  return (
    <Message
      title="Não foi possível carregar esta página"
      action={<Button onClick={retry}>Tentar de novo</Button>}
    >
      O servidor não entregou os dados. Se continuar, confira o estado do
      sistema.
    </Message>
  );
}
