import type { Metadata } from "next";
import { ApprovalCenter } from "@/components/approvals/approval-center";
import { PageHeader } from "@/components/ui/page-header";
import { readSession } from "@/services/server-api";

export const metadata: Metadata = { title: "Aprovações" };

export default async function ApprovalsPage() {
  const session = await readSession();
  const permissions =
    session.state === "authenticated" ? session.user.permissions : [];
  return (
    <div className="max-w-4xl">
      <PageHeader title="Aprovações">
        Os agentes propõem, e você decide. Ao aprovar, a ação acontece de
        verdade, uma única vez.
      </PageHeader>
      <ApprovalCenter
        canDecide={permissions.includes("approvals.decide")}
        canManage={permissions.includes("approvals.manage")}
      />
    </div>
  );
}
