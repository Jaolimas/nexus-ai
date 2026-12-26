import type { ReactNode } from "react";

/** Estados sem conteúdo: vazio, sem permissão, erro. Diz o que houve e o que fazer. */
export function Message({
  title,
  children,
  action,
}: {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="card px-6 py-10">
      <h2 className="text-xl font-semibold tracking-tight">{title}</h2>
      {children ? (
        <p className="mt-2 max-w-[60ch] leading-relaxed text-muted">
          {children}
        </p>
      ) : null}
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  );
}

export function PermissionDenied() {
  return (
    <Message title="Você não tem acesso a esta área">
      Seu papel não inclui esta permissão. Quem administra a organização pode
      alterá-lo.
    </Message>
  );
}

export function Notice({ children }: { children: ReactNode }) {
  return (
    <p className="max-w-[75ch] rounded-2xl bg-caution px-5 py-3.5 leading-relaxed text-warning">
      {children}
    </p>
  );
}

export function StaleAlert({
  error,
  readAt,
}: {
  error: string;
  readAt: string | null;
}) {
  return (
    <p role="alert" className="rounded-2xl bg-caution px-5 py-3.5 text-warning">
      {error}
      {readAt ? ` Os dados abaixo são das ${readAt} e podem ter mudado.` : null}
    </p>
  );
}
