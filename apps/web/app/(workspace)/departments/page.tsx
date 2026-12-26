import type { Metadata } from "next";
import Link from "next/link";
import { PermissionDenied } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { count } from "@/lib/format";
import type { Department } from "@/services/api";
import { load } from "@/services/server-api";

export const metadata: Metadata = { title: "Departamentos" };

export default async function DepartmentsPage() {
  const departments = await load<Department[]>("/departments");
  if (!departments) return <PermissionDenied />;
  return (
    <>
      <PageHeader title="Departamentos">
        {count(departments.length, "área", "áreas")}, cada uma com sua liderança
        e equipe.
      </PageHeader>
      <ul className="divide-y divide-line card">
        {departments.map((department) => {
          const active = department.agents.filter(
            (agent) => agent.status === "active",
          ).length;
          return (
            <li
              key={department.code}
              className="relative grid gap-x-8 gap-y-2 px-5 py-4 transition-colors hover:bg-fill sm:px-6 md:grid-cols-[minmax(0,1fr)_11rem_9rem]"
            >
              <div>
                <Link
                  href={`/departments/${department.code}`}
                  className="text-[17px] font-semibold tracking-tight after:absolute after:inset-0"
                >
                  {department.name}
                </Link>
                <p className="mt-0.5 text-[15px] text-muted">
                  {department.description}
                </p>
              </div>
              <p className="text-[15px]">
                <span className="text-muted md:block">Liderança </span>
                {department.lead?.name ?? "Sem liderança"}
              </p>
              <p className="text-[15px]">
                <span className="text-muted md:block">Equipe </span>
                {active} de {count(department.agents.length, "ativo", "ativos")}
              </p>
            </li>
          );
        })}
      </ul>
    </>
  );
}
