import type { Metadata } from "next";
import Link from "next/link";
import { Message, Notice, PermissionDenied } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { decimal, money } from "@/lib/format";
import type { Usage } from "@/services/api";
import { load } from "@/services/server-api";

export const metadata: Metadata = { title: "Custos de IA" };

const day = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit",
  month: "short",
  timeZone: "UTC",
});
const integer = new Intl.NumberFormat("pt-BR");
const cell = "px-4 py-3 text-right tabular-nums";

export default async function AiCostsPage() {
  const usage = await load<Usage>("/analytics/usage?days=30");
  if (!usage) return <PermissionDenied />;
  const spent = Number(usage.spent_24h_usd);
  const budget = Number(usage.budget_24h_usd);
  const highest = Math.max(
    ...usage.by_day.map((item) => Number(item.estimated_cost_usd)),
    0,
  );
  return (
    <div className="max-w-4xl">
      <PageHeader title="Custos de IA">
        Estimativa em dólares, pela tabela de preços da API do Claude. Com o
        login do Claude, o uso desconta do limite do seu plano, e o valor serve
        só de referência.
      </PageHeader>
      <div className="grid grid-cols-1 gap-10">
        {usage.ai_problem ? <Notice>{usage.ai_problem}</Notice> : null}
        <section className="card px-6 py-5">
          <h2 className="text-muted">Últimas 24 horas</h2>
          <p className="mt-1 text-2xl font-semibold tracking-tight">
            {money(usage.spent_24h_usd)}{" "}
            <span className="text-base font-normal text-muted">
              de {money(usage.budget_24h_usd)}
            </span>
          </p>
          <div
            aria-hidden="true"
            className="mt-4 h-2 overflow-hidden rounded-full bg-line"
          >
            <div
              className="h-full rounded-full bg-clay"
              style={{ width: `${Math.min((spent / budget) * 100, 100)}%` }}
            />
          </div>
          <p className="mt-3 text-sm text-muted">
            Ao atingir o limite, novas tarefas são recusadas e as que estão em
            andamento param.
          </p>
        </section>
        {usage.by_agent.length === 0 ? (
          <Message title="Nenhum uso nos últimos 30 dias">
            Os custos aparecem aqui assim que um agente executar a primeira
            tarefa.
          </Message>
        ) : (
          <>
            <section>
              <h2 className="mb-4 text-xl font-semibold tracking-tight">
                Por dia, últimos 30 dias
              </h2>
              <ul className="card grid gap-2.5 px-6 py-5">
                {usage.by_day.map((item) => (
                  <li
                    key={item.day}
                    className="grid grid-cols-[5.5rem_1fr_5.5rem] items-center gap-3 text-[15px]"
                  >
                    <time
                      dateTime={item.day}
                      className="whitespace-nowrap text-muted"
                    >
                      {day.format(new Date(item.day))}
                    </time>
                    <span aria-hidden="true">
                      <span
                        className="block h-3 min-w-0.5 rounded-r-[4px] bg-clay"
                        style={{
                          width: `${highest ? (Number(item.estimated_cost_usd) / highest) * 100 : 0}%`,
                        }}
                      />
                    </span>
                    <span className="text-right tabular-nums">
                      {money(item.estimated_cost_usd)}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
            <section>
              <h2 className="mb-4 text-xl font-semibold tracking-tight">
                Por agente
              </h2>
              <div className="overflow-x-auto card">
                <table className="w-full min-w-[34rem] text-[15px]">
                  <thead className="text-sm text-muted">
                    <tr className="border-b border-line">
                      <th
                        scope="col"
                        className="px-4 py-3 text-left font-medium"
                      >
                        Agente
                      </th>
                      <th scope="col" className={`${cell} font-medium`}>
                        Chamadas
                      </th>
                      <th scope="col" className={`${cell} font-medium`}>
                        Tokens lidos
                      </th>
                      <th scope="col" className={`${cell} font-medium`}>
                        Tokens gerados
                      </th>
                      <th scope="col" className={`${cell} font-medium`}>
                        Custo
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {usage.by_agent.map((agent) => (
                      <tr key={agent.code}>
                        <th
                          scope="row"
                          className="px-4 py-3 text-left font-medium"
                        >
                          {agent.name}
                        </th>
                        <td className={cell}>{integer.format(agent.calls)}</td>
                        <td className={cell}>
                          {integer.format(agent.input_tokens)}
                        </td>
                        <td className={cell}>
                          {integer.format(agent.output_tokens)}
                        </td>
                        <td className={cell}>
                          {money(agent.estimated_cost_usd)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
            <Stages stages={usage.by_stage} />
            <Missions missions={usage.top_missions} />
          </>
        )}
      </div>
    </div>
  );
}

function Stages({ stages }: { stages: Usage["by_stage"] }) {
  return (
    <section>
      <h2 className="mb-4 text-xl font-semibold tracking-tight">Por etapa</h2>
      <div className="overflow-x-auto card">
        <table className="w-full min-w-[34rem] text-[15px]">
          <thead className="text-sm text-muted">
            <tr className="border-b border-line">
              <th scope="col" className="px-4 py-3 text-left font-medium">
                Etapa
              </th>
              {["Execuções", "Chamadas", "Resposta típica", "Custo"].map(
                (label) => (
                  <th key={label} scope="col" className={`${cell} font-medium`}>
                    {label}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {stages.map((item) => (
              <tr key={item.stage}>
                <th scope="row" className="px-4 py-3 text-left font-medium">
                  {item.stage}
                </th>
                <td className={cell}>{integer.format(item.runs)}</td>
                <td className={cell}>{integer.format(item.calls)}</td>
                <td className={cell}>
                  {decimal.format(item.median_latency_ms / 1000)} s
                </td>
                <td className={cell}>{money(item.estimated_cost_usd)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-sm text-muted">
        Resposta típica é a mediana: metade das chamadas foi mais rápida.
      </p>
    </section>
  );
}

function Missions({ missions }: { missions: Usage["top_missions"] }) {
  if (missions.length === 0) return null;
  return (
    <section>
      <h2 className="mb-4 text-xl font-semibold tracking-tight">
        Missões que mais custaram
      </h2>
      <ul className="divide-y divide-line card">
        {missions.map((item) => (
          <li
            key={item.id}
            className="flex items-baseline justify-between gap-6 px-4 py-3 text-[15px]"
          >
            <Link
              href={`/missions/${item.id}`}
              className="min-w-0 break-words text-accent underline-offset-4 hover:underline"
            >
              {item.title}
            </Link>
            <span className="tabular-nums">
              {money(item.estimated_cost_usd)}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
