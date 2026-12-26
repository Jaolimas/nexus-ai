import type { Metadata } from "next";
import Link from "next/link";
import { AgentList } from "@/components/organization/agent-list";
import { PermissionDenied } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { count } from "@/lib/format";
import type { Department } from "@/services/api";
import { load } from "@/services/server-api";

export async function generateMetadata({
  params,
}: PageProps<"/departments/[code]">): Promise<Metadata> {
  return { title: decodeURIComponent((await params).code).toUpperCase() };
}

export default async function DepartmentPage({
  params,
}: PageProps<"/departments/[code]">) {
  const department = await load<Department>(
    `/departments/${(await params).code}`,
  );
  if (!department) return <PermissionDenied />;
  const { lead } = department;
  const leadIsOutside =
    lead && !department.agents.some((agent) => agent.code === lead.code);
  return (
    <div className="max-w-4xl">
      <PageHeader
        title={department.name}
        back={{ href: "/departments", label: "Departamentos" }}
      >
        {department.description}
      </PageHeader>
      {lead ? (
        <p className="mb-8">
          <span className="text-muted">Liderança: </span>
          <Link
            href={`/employees/${lead.code}`}
            className="text-accent underline-offset-4 hover:underline"
          >
            {lead.name}
          </Link>
          {leadIsOutside ? (
            <span className="text-muted">, da diretoria executiva</span>
          ) : null}
        </p>
      ) : null}
      <h2 className="mb-4 text-xl font-semibold tracking-tight">
        {count(department.agents.length, "funcionário", "funcionários")}
      </h2>
      <AgentList agents={department.agents} />
    </div>
  );
}
