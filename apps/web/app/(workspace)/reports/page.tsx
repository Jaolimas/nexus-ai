import type { Metadata } from "next";
import Link from "next/link";
import { MissionStatusLabel } from "@/components/missions/mission-status";
import { Evidence } from "@/components/reports/evidence";
import { ReportFilter } from "@/components/reports/report-filter";
import { buttonStyles } from "@/components/ui/button";
import { Message, PermissionDenied } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { count, dateTime } from "@/lib/format";
import type {
  ReportList,
  ReportSummary,
  WorkflowSummary,
} from "@/services/api";
import { load } from "@/services/server-api";

export const metadata: Metadata = { title: "Relatórios" };

export default async function ReportsPage({
  searchParams,
}: PageProps<"/reports">) {
  const { workflow } = await searchParams;
  const selected = typeof workflow === "string" ? workflow : "";
  const query = selected ? `?workflow=${encodeURIComponent(selected)}` : "";
  const [reports, workflows] = await Promise.all([
    load<ReportList>(`/reports${query}`),
    load<WorkflowSummary[]>("/workflows"),
  ]);
  if (!reports || !workflows) return <PermissionDenied />;
  return (
    <div className="max-w-4xl">
      <PageHeader title="Relatórios">
        O resultado de cada missão, com fatos separados de conclusões e
        hipóteses.
      </PageHeader>
      <ReportFilter value={selected} options={workflows} />
      {reports.hidden > 0 ? (
        <p className="mb-4 text-muted">
          {count(reports.hidden, "relatório usou", "relatórios usaram")}{" "}
          documentos confidenciais e só aparecem para quem os administra.
        </p>
      ) : null}
      {reports.items.length === 0 ? (
        <Message
          title={
            selected
              ? "Nenhum relatório deste workflow"
              : "Nenhum relatório ainda"
          }
          action={
            <Link href="/workflows" className={buttonStyles("primary")}>
              Escolher um workflow
            </Link>
          }
        >
          Um relatório aparece aqui quando uma missão termina.
        </Message>
      ) : (
        <ul className="divide-y divide-line card">
          {reports.items.map((report) => (
            <Row key={report.mission_id} report={report} />
          ))}
        </ul>
      )}
    </div>
  );
}

function Row({ report }: { report: ReportSummary }) {
  return (
    <li className="relative grid gap-x-6 gap-y-2 px-5 py-5 transition-colors hover:bg-fill sm:grid-cols-[1fr_auto]">
      <div className="min-w-0">
        <h2>
          <Link
            href={`/reports/${report.mission_id}`}
            className="font-semibold tracking-tight break-words after:absolute after:inset-0"
          >
            {report.title}
          </Link>
        </h2>
        <p className="mt-1 line-clamp-2 max-w-[70ch] leading-relaxed text-muted">
          {report.summary}
        </p>
        <p className="mt-2 text-sm text-muted">
          <Evidence evidence={report.evidence} />
          {report.confidential ? ". Confidencial" : null}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 sm:flex-col sm:items-end">
        <MissionStatusLabel status={report.status} />
        {report.finished_at ? (
          <time dateTime={report.finished_at} className="text-sm text-muted">
            {dateTime.format(new Date(report.finished_at))}
          </time>
        ) : null}
      </div>
    </li>
  );
}
