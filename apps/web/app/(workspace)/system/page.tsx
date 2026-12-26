import type { Metadata } from "next";
import { SystemOverview } from "@/components/system-overview";

export const metadata: Metadata = { title: "Estado do sistema" };

export default function SystemPage() {
  return <SystemOverview />;
}
