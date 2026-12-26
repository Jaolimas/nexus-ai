import type { ReactNode } from "react";
import { riskNames } from "@/lib/format";
import type { RunResult } from "@/services/api";

const link = "text-accent underline-offset-4 hover:underline";
const kinds = {
  fact: "Fato",
  inference: "Conclusão do agente",
  hypothesis: "Hipótese",
};
const kindGroups = [
  { kind: "fact", title: "Fatos" },
  { kind: "inference", title: "Conclusões dos agentes" },
  { kind: "hypothesis", title: "Hipóteses a testar" },
] as const;
const sourceNames: Record<string, string> = {
  R: "consulta",
  T: "tarefa",
  M: "memória",
};
const priorities = { high: "alta", medium: "média", low: "baixa" };

export function Section({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section>
      <h2 className="mb-4 text-xl font-semibold tracking-tight">{title}</h2>
      {children}
    </section>
  );
}

/** O resultado tem o mesmo alcance dos documentos usados para chegar a ele. */
export function Confidential({ what }: { what: string }) {
  return (
    <p className="max-w-[75ch] leading-relaxed text-muted">
      {what} usou documentos confidenciais. Só quem administra os documentos a
      vê.
    </p>
  );
}

function Sources({
  sources,
  href,
}: {
  sources: string[];
  href: (source: string) => string;
}) {
  if (sources.length === 0) return null;
  return (
    <>
      . Fonte:{" "}
      {sources.map((source, index) => (
        <span key={source}>
          {index > 0 ? ", " : null}
          {/^[RTM]\d+$/.test(source) ? (
            <a href={href(source)} className={link}>
              {sourceNames[source[0]!]} {source.slice(1)}
            </a>
          ) : (
            "seu pedido"
          )}
        </span>
      ))}
    </>
  );
}

function ActionList({ actions }: { actions: RunResult["proposed_actions"] }) {
  return (
    <ul className="grid gap-4">
      {actions.map((action, index) => (
        <li key={index} className="max-w-[75ch]">
          <p className="font-voice text-lg font-semibold">
            {action.description}
          </p>
          <p className="mt-1 leading-relaxed text-muted">
            {riskNames[action.risk]}. {action.reason}
          </p>
        </li>
      ))}
    </ul>
  );
}

/** Resultado de um agente: conclusão, ações pendentes, recomendações e a base de cada achado. */
export function ResultView({
  result,
  title = "Resultado",
  sourceHref,
  showProposals = false,
  grouped = false,
}: {
  result: RunResult;
  title?: string;
  /** Mostra as ações que ainda não viraram um pedido de aprovação. */
  showProposals?: boolean;
  /** Separa fatos, conclusões e hipóteses em listas. */
  grouped?: boolean;
  sourceHref: (source: string) => string;
}) {
  const { findings, recommendations } = result.structured_result;
  const groups = grouped
    ? kindGroups.map(({ kind, title }) => ({
        title,
        items: findings.filter((finding) => finding.kind === kind),
      }))
    : [{ title: "Em que se baseia", items: findings }];
  const manual = result.proposed_actions.filter(
    ({ type }) => !type || type === "other",
  );
  const proposals = showProposals
    ? result.proposed_actions.filter(({ type }) => type && type !== "other")
    : [];
  return (
    <>
      <Section title={title}>
        <p className="max-w-[66ch] font-voice text-[1.3125rem] leading-[1.6] whitespace-pre-wrap">
          {result.summary}
        </p>
        <p className="mt-3 text-sm text-muted">
          Confiança declarada pelo próprio agente:{" "}
          {Math.round(result.confidence * 100)}%. Texto gerado por IA; confira
          antes de decidir.
        </p>
      </Section>
      {proposals.length > 0 ? (
        <Section title="Ações propostas">
          <p className="mb-4 max-w-[70ch] leading-relaxed text-muted">
            Nada disto foi executado. Cada ação só acontece depois da sua
            aprovação.
          </p>
          <ActionList actions={proposals} />
        </Section>
      ) : null}
      {manual.length > 0 ? (
        <Section title="Cabem a você">
          <p className="mb-4 max-w-[70ch] leading-relaxed text-muted">
            A NEXUS não executa estas ações. O agente só descreveu o que seria
            necessário.
          </p>
          <ActionList actions={manual} />
        </Section>
      ) : null}
      {recommendations.length > 0 ? (
        <Section title="Recomendações">
          <ul className="grid gap-5">
            {recommendations.map((item, index) => (
              <li key={index} className="max-w-[75ch]">
                <p className="font-voice text-lg font-semibold">
                  {item.action}
                </p>
                <p className="mt-1 leading-relaxed text-muted">
                  {item.rationale}
                </p>
                <p className="mt-1 text-sm text-muted">
                  Prioridade {priorities[item.priority]}
                  {item.owner_code
                    ? `, responsável sugerido: ${item.owner_code}`
                    : null}
                </p>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      {groups.map(({ title, items }) =>
        items.length > 0 ? (
          <Section key={title} title={title}>
            <ul className="grid gap-4">
              {items.map((finding, index) => (
                <li key={index} className="max-w-[75ch] leading-relaxed">
                  <span className="font-voice text-lg">
                    {finding.statement}
                  </span>
                  <span className="mt-0.5 block text-sm text-muted">
                    {kinds[finding.kind]}
                    <Sources sources={finding.sources} href={sourceHref} />
                  </span>
                </li>
              ))}
            </ul>
          </Section>
        ) : null,
      )}
      {result.limitations.length > 0 ? (
        <Section title="Limitações">
          <ul className="grid max-w-[75ch] list-disc gap-2 pl-5 leading-relaxed text-muted">
            {result.limitations.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </Section>
      ) : null}
    </>
  );
}
