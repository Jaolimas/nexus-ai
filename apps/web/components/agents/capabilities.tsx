import { money } from "@/lib/format";
import type { AgentWorkspace } from "@/services/api";

function List({ title, items }: { title: string; items: string[] }) {
  return (
    <div>
      <h3 className="font-semibold">{title}</h3>
      <ul className="mt-2 grid list-disc gap-1.5 pl-5 leading-relaxed text-muted">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

export function Capabilities({
  capabilities: agent,
}: {
  capabilities: NonNullable<AgentWorkspace["capabilities"]>;
}) {
  const limits = [
    `Até ${Math.round(agent.timeout_seconds / 60)} minutos por tarefa`,
    `Até ${money(agent.max_cost_usd)} por tarefa`,
    `Até ${agent.max_tool_calls} consultas por tarefa`,
    agent.max_delegated_tasks > 0
      ? `Pode delegar até ${agent.max_delegated_tasks} tarefas à equipe direta`
      : "Não delega tarefas",
  ];
  return (
    <section className="mt-12">
      <h2 className="text-xl font-semibold tracking-tight">
        Como este agente trabalha
      </h2>
      <p className="mt-2 max-w-[65ch] leading-relaxed text-muted">
        {agent.purpose}
      </p>
      <div className="mt-6 grid gap-x-10 gap-y-7 md:grid-cols-2">
        <List title="Responsabilidades" items={agent.responsibilities} />
        <List title="O que não faz" items={agent.restrictions} />
        <List
          title="Ferramentas"
          items={agent.tools.map((tool) =>
            tool.available
              ? tool.label
              : `${tool.label} (fonte desligada ou sem chave)`,
          )}
        />
        <List title="Limites aplicados" items={limits} />
      </div>
      <p className="mt-6 text-sm text-muted">
        Instruções na versão {agent.version}, com o modelo {agent.model}.
      </p>
    </section>
  );
}
