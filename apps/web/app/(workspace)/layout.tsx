import { redirect } from "next/navigation";
import { Brand } from "@/components/brand";
import { MfaPanel } from "@/components/account/mfa-panel";
import { Account } from "@/components/shell/account";
import { DemoBanner } from "@/components/shell/demo-banner";
import { MobileBar } from "@/components/shell/mobile-bar";
import { Navigation } from "@/components/shell/navigation";
import type { MfaState } from "@/services/api";
import { load, readSession } from "@/services/server-api";

export default async function WorkspaceLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const session = await readSession();
  if (session.state === "anonymous") redirect("/login");
  if (session.state === "unavailable") {
    return (
      <main className="grid min-h-dvh place-content-center gap-3 px-6">
        <h1 className="text-2xl font-semibold tracking-tight">
          O servidor não respondeu
        </h1>
        <p className="max-w-[52ch] leading-relaxed text-muted">
          Sua sessão não foi encerrada. Confira se a API e o banco estão em
          execução e recarregue esta página.
        </p>
      </main>
    );
  }
  const { user } = session;
  if (user.mfa_setup_required) {
    const mfa = await load<MfaState>("/auth/mfa");
    return (
      <main className="mx-auto grid min-h-dvh max-w-2xl content-center gap-6 px-6 py-12">
        <Brand />
        <div>
          <h1 className="text-[1.75rem] leading-tight font-semibold tracking-tight">
            Ligue o segundo fator para continuar
          </h1>
          <p className="mt-3 max-w-[60ch] leading-relaxed text-muted">
            Esta instalação decide ações fora da empresa. Por isso a entrada
            pede, além da senha, um código do seu celular.
          </p>
        </div>
        {mfa ? <MfaPanel state={mfa} /> : null}
        <Account user={user} />
      </main>
    );
  }
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[17rem_minmax(0,1fr)]">
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-full focus:bg-accent focus:px-4 focus:py-2 focus:font-semibold focus:text-canvas"
      >
        Ir para o conteúdo
      </a>
      <header className="px-5 pt-5 lg:hidden">
        <Brand />
      </header>
      <aside className="sticky top-0 hidden h-dvh py-3 pl-3 lg:block">
        <div className="glass relative h-full rounded-[1.75rem]">
          <div className="flex h-full flex-col scroll-fade gap-7 rounded-[inherit] px-3 pt-5">
            <div className="px-2">
              <Brand />
            </div>
            <Navigation />
            <div className="mt-auto">
              <Account user={user} />
            </div>
          </div>
        </div>
      </aside>
      <main id="content" tabIndex={-1} className="min-w-0 outline-none">
        {user.demo ? <DemoBanner /> : null}
        <div className="px-5 pt-8 pb-28 sm:px-8 lg:px-10 lg:py-10">
          <div className="mx-auto max-w-6xl">{children}</div>
        </div>
      </main>
      <MobileBar user={user} />
    </div>
  );
}
