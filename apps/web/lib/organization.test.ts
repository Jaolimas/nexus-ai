import { expect, test } from "vitest";
import type { AgentSummary } from "@/services/api";
import { buildTree, publicRoster, teamSize } from "./organization";

const agent = (code: string, manager: string | null) =>
  ({ code, manager: manager ? { code: manager } : null }) as AgentSummary;

test("o quadro público tem os 10 departamentos e 47 cargos da especificação", () => {
  expect(publicRoster).toHaveLength(10);
  expect(publicRoster.reduce((total, { seats }) => total + seats, 0)).toBe(47);
});

test("a hierarquia preserva todos os níveis, em qualquer ordem de entrada", () => {
  const [root, ...others] = buildTree([
    agent("C", "B"),
    agent("B", "A"),
    agent("A", null),
    agent("D", "A"),
  ]);
  expect(others).toEqual([]);
  expect(root!.agent.code).toBe("A");
  expect(root!.reports.map((node) => node.agent.code)).toEqual(["B", "D"]);
  expect(root!.reports[0]!.reports[0]!.agent.code).toBe("C");
  expect(teamSize(root!)).toBe(3);
});
