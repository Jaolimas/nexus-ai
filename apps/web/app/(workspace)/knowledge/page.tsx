import type { Metadata } from "next";
import { KnowledgeBase } from "@/components/knowledge/knowledge-base";
import { PageHeader } from "@/components/ui/page-header";
import type { Department } from "@/services/api";
import { load } from "@/services/server-api";

export const metadata: Metadata = { title: "Documentos" };

export default async function KnowledgePage() {
  const departments = await load<Department[]>("/departments");
  return (
    <div className="max-w-4xl">
      <PageHeader title="Documentos">
        O que os agentes podem consultar sobre a empresa. A classificação decide
        quem lê cada documento.
      </PageHeader>
      <KnowledgeBase departments={departments ?? []} />
    </div>
  );
}
