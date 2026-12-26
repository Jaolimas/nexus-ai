import Link from "next/link";
import { buttonStyles } from "@/components/ui/button";
import { Message } from "@/components/ui/message";

export default function WorkspaceNotFound() {
  return (
    <Message
      title="Esta página não existe"
      action={
        <Link href="/employees" className={buttonStyles("secondary")}>
          Ver funcionários
        </Link>
      }
    >
      O endereço pode estar errado ou o código não pertence à sua organização.
    </Message>
  );
}
