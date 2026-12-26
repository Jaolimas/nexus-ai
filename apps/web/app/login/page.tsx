import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Brand } from "@/components/brand";
import { DemoEntry } from "@/components/demo-entry";
import { LoginForm } from "@/components/login-form";
import { PublicRoster } from "@/components/public-roster";
import { isDemo, readSession } from "@/services/server-api";

export const metadata: Metadata = { title: "Entrar" };

export default async function LoginPage() {
  if ((await readSession()).state === "authenticated") redirect("/dashboard");
  const demo = await isDemo();
  return (
    <main className="grid min-h-dvh lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
      <section className="flex flex-col px-6 py-8 sm:px-12 lg:px-16">
        <Brand />
        <div className="my-auto w-full max-w-sm py-12">
          <h1 className="text-[2.75rem] leading-[1.05] font-semibold tracking-[-0.025em]">
            {demo ? "Conheça a NEXUS AI" : "Entre na sua corporação"}
          </h1>
          <p className="mt-4 mb-8 text-[19px] leading-relaxed text-muted">
            {demo
              ? "Uma empresa fictícia, com missões, relatórios e aprovações para você explorar. Nada pode ser alterado."
              : "Aqui você acompanha os agentes e decide o que eles podem fazer fora da empresa."}
          </p>
          {demo ? <DemoEntry /> : <LoginForm />}
          {demo ? (
            <p className="mt-6 text-sm leading-relaxed text-muted">
              Os agentes escreveram estas respostas em testes do projeto, com
              pedidos, pessoas e documentos inventados. As datas foram
              ajustadas.
            </p>
          ) : null}
        </div>
      </section>
      <aside className="relative isolate hidden place-items-center p-3 lg:grid">
        {/* O vidro só aparece quando há cor atrás dele. */}
        <div
          aria-hidden="true"
          className="absolute inset-0 -z-10 bg-[radial-gradient(30rem_26rem_at_88%_12%,var(--glow-warm),transparent_75%),radial-gradient(32rem_28rem_at_18%_92%,var(--glow-cool),transparent_75%)]"
        />
        <div className="glass relative grid size-full place-items-center rounded-[1.75rem] p-10">
          <PublicRoster />
        </div>
      </aside>
    </main>
  );
}
