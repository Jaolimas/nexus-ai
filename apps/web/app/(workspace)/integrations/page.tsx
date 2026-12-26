import type { Metadata } from "next";
import { IntegrationCard } from "@/components/integrations/integration-card";
import { PermissionDenied } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { count } from "@/lib/format";
import type { Integration } from "@/services/api";
import { load, readSession } from "@/services/server-api";

export const metadata: Metadata = { title: "Integrações" };

export default async function IntegrationsPage() {
  const [integrations, session] = await Promise.all([
    load<Integration[]>("/integrations"),
    readSession(),
  ]);
  if (!integrations) return <PermissionDenied />;
  const canManage =
    session.state === "authenticated" &&
    session.user.permissions.includes("integrations.manage");
  return (
    <div className="max-w-5xl">
      <PageHeader title="Integrações">
        {count(
          integrations.length,
          "fonte externa que os agentes consultam",
          "fontes externas que os agentes consultam",
        )}
        . Cada dado guarda a origem e a data da coleta. Nenhuma fonte altera
        nada fora da NEXUS.
      </PageHeader>
      <ul className="grid grid-cols-1 gap-4">
        {integrations.map((integration) => (
          <IntegrationCard
            key={integration.id}
            integration={integration}
            canManage={canManage}
          />
        ))}
      </ul>
    </div>
  );
}
