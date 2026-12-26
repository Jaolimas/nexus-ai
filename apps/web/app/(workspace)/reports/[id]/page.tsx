import { Download } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import {
  Confidential,
  ResultView,
  Section,
} from "@/components/agents/result-view";
import {
  MissionStatusLabel,
  TaskStatusLabel,
} from "@/components/missions/mission-status";
import { Evidence } from "@/components/reports/evidence";
import { buttonStyles } from "@/components/ui/button";
import { PermissionDenied } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { dateTime } from "@/lib/format";
import type { ReportDetail } from "@/services/api";
import { load } from "@/services/server-api";

export const metadata: Metadata = { title: "Relatório" };

const link = "text-accent underline-offset-4 hover:underline";

export default async function ReportPage({
  params,
}: PageProps<"/reports/[id]">) {
  const { id } = await params;
  if (!/^[0-9a-f-]{36}$/i.test(id)) notFound();
  const report = await load<ReportDetail>(`/reports/${id}`);
  if (!report) return <PermissionDenied />;
  return (
    <div className="max-w-4xl">
      <PageHeader
        title={report.title}
        back={{ href: "/reports", label: "Relatórios" }}
      >
        <p>
          Escrito por {report.author.name}
          {report.finished_at
            ? ` em ${dateTime.format(new Date(report.finished_at))}`
            : null}
          , com <Evidence evidence={report.evidence} />.
        </p>
      </PageHeader>
      <div className="mb-10 flex flex-wrap items-center gap-x-6 gap-y-3">
        <MissionStatusLabel status={report.status} />
        <a
          href={`/api/v1/reports/${id}/markdown`}
          download
          className={buttonStyles("secondary")}
        >
          <Download aria-hidden="true" className="size-4.5" />
          Baixar em Markdown
        </a>
        <Link href={`/missions/${id}`} className={link}>
          Ver a missão
        </Link>
      </div>
      <div className="grid grid-cols-1 gap-10">
        {report.message ? (
          <p className="max-w-[75ch] leading-relaxed text-warning">
            {report.message}
          </p>
        ) : null}
        {report.confidential ? <Confidential what="Esta missão" /> : null}
        <ResultView
          title="Resumo"
          result={report.result}
          grouped
          sourceHref={(source) => `#${source}`}
        />
        <Section title="Quem trabalhou">
          <ul className="divide-y divide-line card">
            {report.tasks.map((task) => (
              <li
                key={task.key}
                id={task.key}
                className="grid scroll-mt-16 gap-x-6 gap-y-1 px-5 py-4 target:bg-fill sm:grid-cols-[1fr_auto]"
              >
                <div className="min-w-0">
                  <h3 className="font-medium break-words">
                    {task.key}. {task.title}
                  </h3>
                  <p className="mt-1 text-[15px] text-muted">
                    {task.agent.name}
                    {task.run_id ? (
                      <>
                        {". "}
                        <Link href={`/tasks/${task.run_id}`} className={link}>
                          Abrir a entrega e as fontes
                        </Link>
                      </>
                    ) : null}
                  </p>
                </div>
                <TaskStatusLabel status={task.status} paused={false} />
              </li>
            ))}
          </ul>
        </Section>
        <Section title="Pedido original">
          <p className="max-w-[75ch] leading-relaxed break-words whitespace-pre-wrap text-muted">
            {report.objective}
          </p>
        </Section>
      </div>
    </div>
  );
}
