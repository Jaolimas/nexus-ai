"use client";

import Link from "next/link";
import { MissionForm } from "@/components/missions/mission-board";
import { buttonStyles } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { usePolling } from "@/hooks/use-polling";
import { api } from "@/services/api";

const TITLE = "O que você quer que a equipe faça?";
const EXAMPLE =
  "Tenho uma loja de roupas em Campinas e vendo pelo Instagram. Quero aumentar as vendas em março, com até R$ 1.000 para divulgação. Prepare um plano com público, ideias de posts e como medir o resultado.";
const shortcuts = [
  ["marketing-campaign", "Divulgar um produto"],
  ["lead-generation", "Encontrar clientes"],
  ["competitor-intelligence", "Comparar concorrentes"],
  ["financial-health", "Entender as finanças"],
  ["recruitment", "Contratar alguém"],
] as const;

/** O pedido é a ação principal da NEXUS, por isso abre o dashboard. */
export function RequestBox({ demo }: { demo: boolean }) {
  const { data, error, denied } = usePolling(api.missions);
  // Se a leitura falhar, o dashboard já mostra o aviso.
  if (denied || (error && !data)) return null;
  if (!data) return <Skeleton className="mb-6 h-72" />;
  return (
    <section className="mb-6 card px-5 py-5 sm:px-6">
      {demo ? (
        <>
          <h2 className="text-xl font-semibold tracking-tight">{TITLE}</h2>
          <p className="mt-1 max-w-[65ch] leading-relaxed text-muted">
            É aqui que o pedido começa. Nesta demonstração os agentes não
            trabalham, então veja um exemplo:
          </p>
          <blockquote className="mt-3 max-w-[75ch] rounded-2xl bg-fill px-5 py-4 leading-relaxed">
            {EXAMPLE}
          </blockquote>
          <Link href="/reports" className={`mt-5 ${buttonStyles("primary")}`}>
            Ver um resultado pronto
          </Link>
        </>
      ) : data.problem ? (
        <>
          <h2 className="text-xl font-semibold tracking-tight">{TITLE}</h2>
          <p className="mt-1 mb-5 max-w-[65ch] leading-relaxed text-muted">
            {data.problem}
          </p>
          <Link href="/employees" className={buttonStyles("primary")}>
            Abrir funcionários
          </Link>
        </>
      ) : (
        <MissionForm
          defaultBudget={data.default_budget_usd}
          title={TITLE}
          placeholder={`Exemplo: ${EXAMPLE}`}
        />
      )}
      <h3 className="mt-6 mb-2 text-[15px] text-muted">
        Ou comece por um trabalho pronto
      </h3>
      <ul className="flex flex-wrap gap-2">
        {shortcuts.map(([code, label]) => (
          <li key={code}>
            <Link
              href={`/workflows/${code}`}
              className={buttonStyles("secondary")}
            >
              {label}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
