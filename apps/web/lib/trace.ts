import type { TraceSpan } from "@/services/api";

export type Row = TraceSpan & {
  depth: number;
  /** Posição e largura na linha do tempo, em porcentagem. */
  left: number;
  width: number;
};

/** Uma espera mais longa que isto é encurtada, para o trabalho não sumir ao lado dela. */
const LONGEST_GAP = 3000;

const start = (span: TraceSpan) => Date.parse(span.started_at);

/** Ordena o rastro em árvore e posiciona cada etapa em uma linha do tempo sem as esperas. */
export function layout(spans: TraceSpan[], now: number): Row[] {
  const end = (span: TraceSpan) =>
    span.ended_at ? Date.parse(span.ended_at) : now;
  const ids = new Set(spans.map((span) => span.id));
  const children = new Map<string | null, TraceSpan[]>();
  for (const span of [...spans].sort((a, b) => start(a) - start(b))) {
    const parent =
      span.parent_id && ids.has(span.parent_id) ? span.parent_id : null;
    children.set(parent, [...(children.get(parent) ?? []), span]);
  }

  // Só a IA e as consultas trabalham de fato; o resto contém trabalho ou espera uma pessoa.
  const work = spans
    .filter(({ kind }) => kind === "model" || kind === "tool")
    .map((span) => [start(span), end(span)] as const)
    .sort((a, b) => a[0] - b[0]);
  const from = Math.min(...spans.map(start));
  const marks: { at: number; shift: number }[] = [];
  let shift = from;
  let reached = from;
  for (const [begin, finish] of work) {
    const gap = begin - reached;
    if (gap > LONGEST_GAP) {
      marks.push({ at: reached + LONGEST_GAP, shift });
      shift += gap - LONGEST_GAP;
      marks.push({ at: begin, shift });
    }
    reached = Math.max(reached, finish);
  }
  marks.push({ at: reached + LONGEST_GAP, shift });
  const position = (moment: number) => {
    const last = marks.at(-1)!;
    if (moment >= last.at) return last.at - last.shift;
    for (let index = marks.length - 2; index >= 1; index -= 2) {
      const resume = marks[index]!;
      const pause = marks[index - 1]!;
      if (moment >= resume.at) return moment - resume.shift;
      if (moment >= pause.at) return pause.at - pause.shift;
    }
    return moment - from;
  };
  const total = Math.max(...spans.map((span) => position(end(span))), 1);

  const rows: Row[] = [];
  const visit = (parent: string | null, depth: number) => {
    for (const span of children.get(parent) ?? []) {
      const left = (position(start(span)) / total) * 100;
      const right = (position(end(span)) / total) * 100;
      rows.push({ ...span, depth, left, width: Math.max(right - left, 0) });
      visit(span.id, depth + 1);
    }
  };
  visit(null, 0);
  return rows;
}
