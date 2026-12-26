import type { Metadata } from "next";
import { OrgTree } from "@/components/organization/org-tree";
import { PermissionDenied } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { buildTree } from "@/lib/organization";
import type { AgentPage } from "@/services/api";
import { load } from "@/services/server-api";

export const metadata: Metadata = { title: "Organograma" };

export default async function OrganizationChartPage() {
  const page = await load<AgentPage>("/agents?limit=100");
  if (!page) return <PermissionDenied />;
  return (
    <>
      <PageHeader title="Organograma">
        Quem responde a quem. Selecione um nome para ver o perfil.
      </PageHeader>
      <OrgTree roots={buildTree(page.items)} />
    </>
  );
}
