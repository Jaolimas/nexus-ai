import type { Metadata } from "next";
import { MfaPanel } from "@/components/account/mfa-panel";
import { PageHeader } from "@/components/ui/page-header";
import type { MfaState } from "@/services/api";
import { load, readSession } from "@/services/server-api";

export const metadata: Metadata = { title: "Minha conta" };

export default async function AccountPage() {
  const [session, mfa] = await Promise.all([
    readSession(),
    load<MfaState>("/auth/mfa"),
  ]);
  if (session.state !== "authenticated" || !mfa) return null;
  const { user } = session;
  return (
    <>
      <PageHeader title="Minha conta" />
      <dl className="grid max-w-2xl gap-x-8 gap-y-4 border-b border-line pb-8 sm:grid-cols-[10rem_minmax(0,1fr)]">
        {[
          ["Nome", user.display_name],
          ["E-mail", user.email],
          ["Papel", user.roles.join(", ")],
          ["Organização", user.organization_name],
        ].map(([term, value]) => (
          <div key={term} className="contents">
            <dt className="text-muted">{term}</dt>
            <dd className="-mt-3 break-words sm:mt-0">{value}</dd>
          </div>
        ))}
      </dl>
      <section aria-labelledby="mfa" className="mt-8">
        <h2 id="mfa" className="text-xl font-semibold tracking-tight">
          Segundo fator
        </h2>
        <p className="mt-2 mb-6 max-w-[65ch] leading-relaxed text-muted">
          {user.demo
            ? "Além da senha, a entrada pede um código do celular. Nesta demonstração ele não pode ser ligado."
            : "Além da senha, a entrada pede um código do seu celular. Quem descobrir a senha não consegue entrar."}
        </p>
        {user.demo ? null : <MfaPanel state={mfa} />}
      </section>
    </>
  );
}
