import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { MissionView } from "@/components/missions/mission-view";
import { PageHeader } from "@/components/ui/page-header";

export const metadata: Metadata = { title: "Missão" };

export default async function MissionPage({
  params,
}: PageProps<"/missions/[id]">) {
  const { id } = await params;
  if (!/^[0-9a-f-]{36}$/i.test(id)) notFound();
  return (
    <div className="max-w-4xl">
      <PageHeader
        title="Missão"
        back={{ href: "/missions", label: "Missões" }}
      />
      <MissionView id={id} />
    </div>
  );
}
