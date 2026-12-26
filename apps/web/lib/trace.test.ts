import { expect, test } from "vitest";
import type { TraceSpan } from "@/services/api";
import { layout } from "./trace";

const at = (seconds: number) =>
  new Date(Date.UTC(2026, 11, 26) + seconds * 1000).toISOString();
const span = (
  id: string,
  parent_id: string | null,
  kind: TraceSpan["kind"],
  start: number,
  end: number | null,
): TraceSpan => ({
  id,
  parent_id,
  kind,
  name: id,
  status: "ok",
  started_at: at(start),
  ended_at: end === null ? null : at(end),
  agent: null,
  detail: null,
  model: null,
  input_tokens: null,
  output_tokens: null,
  cost: null,
});

test("monta a árvore em ordem e mantém o que perdeu o pai", () => {
  const rows = layout(
    [
      span("tool", "run", "tool", 2, 3),
      span("run", null, "agent", 0, 10),
      span("model", "run", "model", 0, 2),
      span("child", "tool", "agent", 2, 3),
      span("lost", "gone", "tool", 5, 6),
    ],
    0,
  );
  expect(rows.map(({ id, depth }) => [id, depth])).toEqual([
    ["run", 0],
    ["model", 1],
    ["tool", 1],
    ["child", 2],
    ["lost", 0],
  ]);
});

test("encurta a espera por uma pessoa sem esconder o trabalho", () => {
  const rows = layout(
    [
      span("mission", null, "mission", 0, 7210),
      span("plan", "mission", "model", 0, 10),
      span("approval", "mission", "approval", 10, 7200),
      span("task", "mission", "model", 7200, 7210),
    ],
    0,
  );
  const by = Object.fromEntries(rows.map((row) => [row.id, row]));
  // 10 s de trabalho, 3 s de espera encurtada e mais 10 s de trabalho.
  expect(by.plan!.width).toBeCloseTo((10 / 23) * 100);
  expect(by.approval!.width).toBeCloseTo((3 / 23) * 100);
  expect(by.task!.left).toBeCloseTo((13 / 23) * 100);
  expect(by.mission!.width).toBeCloseTo(100);
});

test("uma etapa em andamento vai até agora", () => {
  const rows = layout(
    [span("run", null, "agent", 0, null), span("m", "run", "model", 0, 2)],
    Date.parse(at(4)),
  );
  expect(rows[0]!.width).toBeCloseTo(100);
  expect(rows[1]!.width).toBeCloseTo(50);
});
