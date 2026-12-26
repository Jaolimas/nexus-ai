import type { Metadata } from "next";
import { DashboardOverview } from "@/components/dashboard-overview";
import { RequestBox } from "@/components/request-box";
import { isDemo } from "@/services/server-api";

export const metadata: Metadata = { title: "Dashboard" };

export default async function DashboardPage() {
  const demo = await isDemo();
  return (
    <DashboardOverview>
      <RequestBox demo={demo} />
    </DashboardOverview>
  );
}
