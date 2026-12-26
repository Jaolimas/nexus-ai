import type { Metadata } from "next";
import Link from "next/link";
import { EmployeeFilters } from "@/components/organization/employee-filters";
import { EmployeeTable } from "@/components/organization/employee-table";
import { buttonStyles } from "@/components/ui/button";
import { Message, PermissionDenied } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { count, statusNames } from "@/lib/format";
import type { AgentPage, Department } from "@/services/api";
import { load } from "@/services/server-api";

export const metadata: Metadata = { title: "Funcionários" };

export default async function EmployeesPage({
  searchParams,
}: PageProps<"/employees">) {
  const params = await searchParams;
  const read = (name: string) => {
    const value = params[name];
    return typeof value === "string" ? value.slice(0, 100) : "";
  };
  const status = read("status");
  const values = {
    q: read("q"),
    department: read("department").slice(0, 20),
    // Um valor desconhecido na URL seria recusado pela API; aqui equivale a não filtrar.
    status: Object.hasOwn(statusNames, status) ? status : "",
  };
  const query = new URLSearchParams({ limit: "100" });
  for (const [name, value] of Object.entries(values))
    if (value) query.set(name, value);

  const [page, departments] = await Promise.all([
    load<AgentPage>(`/agents?${query}`),
    load<Department[]>("/departments"),
  ]);
  if (!page || !departments) return <PermissionDenied />;

  const filtered = Object.values(values).some(Boolean);
  return (
    <>
      <PageHeader title="Funcionários">
        <p role="status">
          {filtered
            ? count(
                page.total,
                "funcionário encontrado",
                "funcionários encontrados",
              )
            : count(page.total, "cargo na corporação", "cargos na corporação")}
        </p>
      </PageHeader>
      <EmployeeFilters departments={departments} values={values} />
      {page.items.length > 0 ? (
        <EmployeeTable agents={page.items} />
      ) : filtered ? (
        <Message
          title="Nenhum funcionário com esses filtros"
          action={
            // Navegação completa: também limpa o texto digitado nos campos.
            // eslint-disable-next-line @next/next/no-html-link-for-pages
            <a href="/employees" className={buttonStyles("secondary")}>
              Limpar filtros
            </a>
          }
        >
          Tente outro termo ou amplie a busca para todos os departamentos.
        </Message>
      ) : (
        <Message
          title="O quadro de cargos está vazio"
          action={
            <Link href="/system" className={buttonStyles("secondary")}>
              Ver estado do sistema
            </Link>
          }
        >
          Os cargos são criados quando a NEXUS inicia. Reinicie com npm run dev
          para aplicá-los.
        </Message>
      )}
    </>
  );
}
