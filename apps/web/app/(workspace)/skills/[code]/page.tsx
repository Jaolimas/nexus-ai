import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import { SkillDocs } from "@/components/skills/skill-docs";
import { SkillTrial } from "@/components/skills/skill-trial";
import { PermissionDenied } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { count, dateTime } from "@/lib/format";
import type { SkillDetail } from "@/services/api";
import { load, readSession } from "@/services/server-api";

export const metadata: Metadata = { title: "Skill" };

const link = "text-accent underline-offset-4 hover:underline";

function Fact({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-sm text-muted">{term}</dt>
      <dd className="mt-1">{children}</dd>
    </div>
  );
}

function Schema({ title, value }: { title: string; value: unknown }) {
  return (
    <details className="px-5 py-3.5">
      <summary className="cursor-pointer">{title}</summary>
      <pre className="mt-3 max-h-96 overflow-auto text-sm break-words whitespace-pre-wrap">
        {JSON.stringify(value, null, 2)}
      </pre>
    </details>
  );
}

export default async function SkillPage({
  params,
}: PageProps<"/skills/[code]">) {
  const { code } = await params;
  const [skill, session] = await Promise.all([
    load<SkillDetail>(`/skills/${code}`),
    readSession(),
  ]);
  if (!skill) return <PermissionDenied />;
  const canRun =
    session.state === "authenticated" &&
    session.user.permissions.includes("agents.run");
  const registered = skill.versions.find(
    (item) => item.version === skill.version,
  );
  return (
    <div className="max-w-4xl">
      <PageHeader
        title={skill.name}
        back={{ href: "/skills", label: "Skills" }}
      >
        {skill.description}
      </PageHeader>
      <dl className="grid gap-x-8 gap-y-5 card px-6 py-5 sm:grid-cols-3">
        <Fact term="Versão">
          {skill.version}
          {registered
            ? `, desde ${dateTime.format(new Date(registered.registered_at))}`
            : null}
        </Fact>
        <Fact term="Cargo responsável">
          {skill.owner ? (
            <Link href={`/employees/${skill.owner.code}`} className={link}>
              {skill.owner.name}
            </Link>
          ) : (
            "Sem responsável"
          )}
        </Fact>
        <Fact term="Uso em tarefas">
          {skill.uses === 0
            ? "Nenhum ainda"
            : `${count(skill.uses, "vez", "vezes")}, ${count(skill.failures, "recusa ou falha", "recusas ou falhas")}`}
        </Fact>
        <Fact term="Confere a origem dos números">
          {skill.checks_numbers ? "Sim" : "Não se aplica"}
        </Fact>
        <Fact term="Testes automáticos">
          {count(skill.tests.length, "roteiro", "roteiros")}
        </Fact>
        <Fact term="Quem usa">
          {skill.agents.length > 0 ? (
            <ul>
              {skill.agents.map((agent) => (
                <li key={agent.code}>
                  <Link href={`/employees/${agent.code}`} className={link}>
                    {agent.name}
                  </Link>
                  {agent.skill_enabled ? null : (
                    <span className="ml-2 text-sm text-warning">Desligada</span>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            "Nenhum agente pronto ainda"
          )}
        </Fact>
      </dl>
      <div className="mt-12 grid grid-cols-1 gap-12">
        <section>
          <h2 className="mb-5 text-xl font-semibold tracking-tight">
            Como funciona
          </h2>
          <SkillDocs markdown={skill.documentation} />
        </section>
        {canRun ? <SkillTrial code={code} example={skill.example} /> : null}
        <section>
          <h2 className="mb-4 text-xl font-semibold tracking-tight">
            Detalhes técnicos
          </h2>
          <div className="divide-y divide-line card">
            <Schema title="Formato da entrada" value={skill.input_schema} />
            <Schema title="Formato da saída" value={skill.output_schema} />
            <details className="px-5 py-3.5">
              <summary className="cursor-pointer">Instrução ao agente</summary>
              <p className="mt-3 max-w-[75ch] leading-relaxed text-muted">
                {skill.instructions}
              </p>
            </details>
          </div>
        </section>
      </div>
    </div>
  );
}
