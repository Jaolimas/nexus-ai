import type { Metadata } from "next";
import Link from "next/link";
import { Figure, Plain, ShareValue } from "@/components/performance";
import { Message, PermissionDenied } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { decimal, elapsed, money } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Performance } from "@/services/api";
import { load } from "@/services/server-api";

export const metadata: Metadata = { title: "Indicadores" };

const periods = [7, 30, 90];
const cell = "px-4 py-3 text-right tabular-nums";
const missing = <span className="text-muted">Ainda sem dados</span>;

export default async function PerformancePage({
  searchParams,
}: PageProps<"/performance">) {
  const asked = Number((await searchParams).days);
  const days = periods.includes(asked) ? asked : 30;
  const data = await load<Performance>(`/analytics/performance?days=${days}`);
  if (!data) return <PermissionDenied />;
  const { overview } = data;
  return (
    <div className="max-w-4xl">
      <PageHeader title="Indicadores">
        Calculados agora, com o que os agentes fizeram de verdade. Cada
        porcentagem mostra os números de onde saiu.
      </PageHeader>
      <nav aria-label="Período" className="mb-8 flex flex-wrap gap-2">
        {periods.map((value) => (
          <Link
            key={value}
            href={`/performance?days=${value}`}
            aria-current={value === days ? "page" : undefined}
            className={cn(
              "inline-flex min-h-10 items-center rounded-full px-4 text-[15px] font-medium",
              value === days
                ? "bg-fill text-ink"
                : "text-muted hover:bg-fill hover:text-ink",
            )}
          >
            {value} dias
          </Link>
        ))}
      </nav>
      <div className="grid grid-cols-1 gap-10">
        <Group title="Entrega">
          <Figure term="Tarefas concluídas">
            <ShareValue share={overview.task_completion} unit="encerradas" />
          </Figure>
          <Figure term="Missões concluídas por inteiro">
            <ShareValue share={overview.mission_completion} unit="encerradas" />
          </Figure>
          <Figure term="Tempo típico por tarefa">
            {overview.median_task_seconds === null ? (
              missing
            ) : (
              <Plain>{elapsed(overview.median_task_seconds)}</Plain>
            )}
          </Figure>
          <Figure term="Custo médio por missão">
            {overview.average_mission_cost === null ? (
              missing
            ) : (
              <Plain>{money(overview.average_mission_cost)}</Plain>
            )}
          </Figure>
        </Group>
        <Group title="Qualidade e controle">
          <Figure term="Achados com fonte citada">
            <ShareValue share={overview.evidence_coverage} unit="achados" />
          </Figure>
          <Figure term="Ações executadas com aprovação">
            <ShareValue
              share={overview.approval_compliance}
              unit="executadas"
            />
          </Figure>
          <Figure term="Ações que você recusou ou corrigiu">
            <ShareValue share={overview.human_override} unit="decididas" />
          </Figure>
          <Figure term="Precisão factual">
            <span className="text-muted">Não medida</span>
            <span className="block text-sm text-muted">
              Exige uma pessoa conferindo cada fato.
            </span>
          </Figure>
        </Group>
        <Group title="Funcionamento">
          <Figure term="Consultas que funcionaram">
            <ShareValue share={overview.tool_success} unit="consultas" />
          </Figure>
          <Figure term="Chamadas à IA que falharam">
            <ShareValue share={overview.model_failures} unit="chamadas" />
          </Figure>
          <Figure term="Resposta típica da IA">
            {overview.median_model_ms === null ? (
              missing
            ) : (
              <Plain>{decimal.format(overview.median_model_ms / 1000)} s</Plain>
            )}
          </Figure>
        </Group>
        <section>
          <h2 className="mb-4 text-xl font-semibold tracking-tight">
            Por agente
          </h2>
          {data.by_agent.length === 0 ? (
            <Message title="Nenhum trabalho neste período">
              Os números aparecem quando um agente encerra a primeira tarefa.
            </Message>
          ) : (
            <div className="overflow-x-auto card">
              <table className="w-full min-w-[40rem] text-[15px]">
                <thead className="text-sm text-muted">
                  <tr className="border-b border-line">
                    <th scope="col" className="px-4 py-3 text-left font-medium">
                      Agente
                    </th>
                    {[
                      "Concluídas",
                      "Achados com fonte",
                      "Consultas certas",
                      "Tempo típico",
                      "Custo",
                    ].map((label) => (
                      <th
                        key={label}
                        scope="col"
                        className={`${cell} font-medium`}
                      >
                        {label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {data.by_agent.map((agent) => (
                    <tr key={agent.code}>
                      <th
                        scope="row"
                        className="px-4 py-3 text-left font-medium"
                      >
                        <Link
                          href={`/employees/${agent.code}`}
                          className="text-accent underline-offset-4 hover:underline"
                        >
                          {agent.name}
                        </Link>
                      </th>
                      <td className={cell}>
                        {agent.completed} de {agent.tasks}
                      </td>
                      <td className={cell}>
                        {agent.sourced} de {agent.findings}
                      </td>
                      <td className={cell}>
                        {agent.tool_ok} de {agent.tool_calls}
                      </td>
                      <td className={cell}>
                        {agent.median_seconds === null
                          ? "Sem dados"
                          : elapsed(agent.median_seconds)}
                      </td>
                      <td className={cell}>{money(agent.cost)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
        <p className="max-w-[70ch] text-sm leading-relaxed text-muted">
          Tarefas e missões canceladas ficam fora das contas. Tempo e resposta
          típicos são a mediana. O custo é uma estimativa pela tabela de preços
          da API do Claude.
        </p>
      </div>
    </div>
  );
}

function Group({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section>
      <h2 className="mb-4 text-xl font-semibold tracking-tight">{title}</h2>
      <dl className="grid gap-x-8 gap-y-6 card px-6 py-5 sm:grid-cols-2">
        {children}
      </dl>
    </section>
  );
}
