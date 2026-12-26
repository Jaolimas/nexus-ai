import type { Metadata } from "next";
import { MissionBoard } from "@/components/missions/mission-board";
import { PageHeader } from "@/components/ui/page-header";

export const metadata: Metadata = { title: "Missões" };

export default function MissionsPage() {
  return (
    <div className="max-w-4xl">
      <PageHeader title="Missões">
        Um objetivo dividido entre vários agentes, com revisão e relatório
        final.
      </PageHeader>
      <MissionBoard />
    </div>
  );
}
