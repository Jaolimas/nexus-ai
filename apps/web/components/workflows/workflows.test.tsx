import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ResultView } from "@/components/agents/result-view";
import { stages } from "@/lib/workflow";
import type {
  AgentRef,
  RunResult,
  WorkflowDetail,
  WorkflowTask,
} from "@/services/api";
import { TeamActivation } from "./team-activation";
import { WorkflowForm } from "./workflow-form";

const router = vi.hoisted(() => ({ push: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const director: AgentRef = {
  code: "HR-001",
  name: "HR Director",
  role: "lead",
  status: "planned",
};
const task = (key: string, ...depends_on: string[]): WorkflowTask => ({
  key,
  title: key,
  objective: "",
  agent: director,
  depends_on,
  criteria: [],
  required: true,
});
const workflow: WorkflowDetail = {
  code: "recruitment",
  version: 1,
  name: "Recrutamento",
  purpose: "",
  deliverable: "",
  notice: "Tire os dados pessoais.",
  inputs: [
    {
      id: "role",
      label: "A vaga",
      hint: "O trabalho.",
      example: null,
      required: true,
      long: true,
    },
    {
      id: "resumes",
      label: "Currículos",
      hint: "O texto.",
      example: null,
      required: false,
      long: true,
    },
  ],
  tasks: [],
  reporter: director,
  inactive: [director],
  can_activate: true,
  problem: null,
  default_budget_usd: "1.50",
  runs: [],
};

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json({ id: "m9" }, { status: 202 })),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

test("agrupa em uma etapa o que pode acontecer ao mesmo tempo", () => {
  const plan = [
    task("T1"),
    task("T2", "T1"),
    task("T3", "T1"),
    task("T4", "T1", "T3"),
  ];
  expect(stages(plan).map((items) => items.map(({ key }) => key))).toEqual([
    ["T1"],
    ["T2", "T3"],
    ["T4"],
  ]);
});

test("aponta o campo que falta antes de enviar", async () => {
  render(<WorkflowForm workflow={workflow} />);
  expect(screen.getByText("Tire os dados pessoais.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Preparar missão" }));
  const role = screen.getByLabelText("A vaga");
  expect(role.getAttribute("aria-invalid")).toBe("true");
  expect(document.activeElement).toBe(role);
  expect(fetch).not.toHaveBeenCalled();

  fireEvent.change(role, { target: { value: "Atendimento" } });
  fireEvent.click(screen.getByRole("button", { name: "Preparar missão" }));
  await waitFor(() => expect(router.push).toHaveBeenCalledWith("/missions/m9"));
  const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
  expect(path).toBe("/api/v1/workflows/recruitment/runs");
  expect(JSON.parse(String(init?.body))).toEqual({
    answers: { role: "Atendimento" },
    budget_usd: "1.50",
  });
});

test("ativa a equipe só para quem administra os agentes", async () => {
  vi.mocked(fetch).mockResolvedValue(new Response(null, { status: 204 }));
  const { rerender } = render(<TeamActivation workflow={workflow} />);
  fireEvent.click(screen.getByRole("button", { name: "Ativar equipe" }));
  await waitFor(() => expect(router.refresh).toHaveBeenCalled());
  rerender(<TeamActivation workflow={{ ...workflow, can_activate: false }} />);
  expect(screen.queryByRole("button")).toBeNull();
});

test("o relatório separa fatos de hipóteses", () => {
  const result: RunResult = {
    summary: "Siga.",
    structured_result: {
      findings: [
        { statement: "Pode crescer.", kind: "hypothesis", sources: [] },
        { statement: "Cresceu 3%.", kind: "fact", sources: ["T1"] },
      ],
      recommendations: [],
    },
    proposed_actions: [],
    confidence: 0.6,
    limitations: [],
  };
  render(<ResultView result={result} grouped sourceHref={(s) => `#${s}`} />);
  const titles = screen.getAllByRole("heading").map((h) => h.textContent);
  expect(titles).toEqual(["Resultado", "Fatos", "Hipóteses a testar"]);
  expect(screen.getByRole("link", { name: "tarefa 1" })).toBeTruthy();
});
