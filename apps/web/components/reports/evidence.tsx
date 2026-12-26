import { count } from "@/lib/format";
import type { ReportSummary } from "@/services/api";

/** Quanto do relatório é fato com fonte e quanto é interpretação. */
export function Evidence({ evidence }: Pick<ReportSummary, "evidence">) {
  return (
    <span>
      {count(evidence.fact, "fato", "fatos")},{" "}
      {count(evidence.inference, "conclusão", "conclusões")} e{" "}
      {count(evidence.hypothesis, "hipótese", "hipóteses")}
    </span>
  );
}
