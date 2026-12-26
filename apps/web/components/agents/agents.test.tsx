import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { RunDetail } from "@/services/api";
import { StatusButton, TaskForm } from "./agent-controls";
import { RunReport } from "./run-report";

const router = vi.hoisted(() => ({
  replace: vi.fn(),
  push: vi.fn(),
  refresh: vi.fn(),
}));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const running: RunDetail = {
  id: "run-1",
  agent: {
    code: "EXEC-001",
    name: "CEO Agent",
    role: "executive",
    status: "active",
  },
  objective: "Avalie a empresa.",
  status: "running",
  error_message: null,
  created_at: "2026-12-26T12:00:00Z",
  finished_at: null,
  delegated: false,
  estimated_cost_usd: "0.0140",
  parent_run_id: null,
  mission_id: null,
  purpose: "direct",
  result: null,
  model: "claude-haiku-5-5",
  definition_version: 1,
  confidential: false,
  memories: [],
  cancel_requested: false,
  approvals: [],
  steps: [],
};

const completed: RunDetail = {
  ...running,
  status: "completed",
  finished_at: "2026-12-26T12:01:05Z",
  steps: [
    {
      position: 1,
      tool: "organization_overview",
      label: "Consultar a organização",
      skill_version: null,
      arguments: {},
      result: [],
      status: "ok",
      child_run_id: null,
      duration_ms: 3,
    },
    {
      position: 2,
      tool: "budget_analysis",
      label: "Análise orçamentária",
      skill_version: 1,
      arguments: {},
      result: { result: {}, unverified: { numbers: [7] } },
      status: "ok",
      child_run_id: null,
      duration_ms: 1,
    },
  ],
  result: {
    summary: "Quatro cargos ativos.",
    structured_result: {
      findings: [
        { statement: "Há 47 cargos.", kind: "fact", sources: ["R1", "pedido"] },
      ],
      recommendations: [],
    },
    proposed_actions: [
      { description: "Contratar", risk: "high", reason: "Custa dinheiro." },
      {
        type: "save_file",
        description: "Salvar o plano",
        risk: "low",
        reason: "A pessoa pediu.",
      },
    ],
    confidence: 0.7,
    limitations: ["Sem dados de receita."],
  },
};

let respond: () => Response;
beforeEach(() => {
  vi.useFakeTimers();
  vi.clearAllMocks();
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => respond()),
  );
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});
const flush = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));

test("acompanha a tarefa até o resultado e mostra de onde vem cada fato", async () => {
  respond = () => Response.json(running);
  render(<RunReport id="run-1" />);
  await flush();
  expect(screen.getByRole("status").textContent).toBe("Em andamento");
  respond = () => Response.json(completed);
  await flush(1500);
  expect(screen.getByRole("status").textContent).toBe("Concluída");
  expect(screen.getByText(/levou 1 min 5 s/)).toBeTruthy();
  expect(
    screen.getByRole("link", { name: "consulta 1" }).getAttribute("href"),
  ).toBe("#R1");
  // O que cabe a uma pessoa não se mistura com o que a NEXUS executa.
  expect(screen.getByText(/A NEXUS não executa estas ações/)).toBeTruthy();
  expect(screen.getByText(/Nada disto foi executado/)).toBeTruthy();
  expect(screen.getByText("Salvar o plano")).toBeTruthy();
  expect(screen.getByText("Sem dados de receita.")).toBeTruthy();
  expect(screen.getByText("Skill, versão 1")).toBeTruthy();
  expect(screen.getAllByText("Usa números sem fonte")).toHaveLength(1);
  expect(screen.queryByRole("button", { name: "Cancelar tarefa" })).toBeNull();
});

test("um cancelamento recusado volta a oferecer o botão", async () => {
  respond = () => Response.json(running);
  render(<RunReport id="run-1" />);
  await flush();
  respond = () =>
    Response.json(
      { error: { message: "Esta tarefa já terminou." } },
      { status: 409 },
    );
  fireEvent.click(screen.getByRole("button", { name: "Cancelar tarefa" }));
  await flush();
  expect(screen.getByText("Esta tarefa já terminou.")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Cancelar tarefa" })).toBeTruthy();
});

test("envia a tarefa uma vez e abre o acompanhamento", async () => {
  respond = () => Response.json({ id: "run-1" }, { status: 202 });
  render(<TaskForm code="EXEC-001" name="CEO Agent" />);
  const send = screen.getByRole("button", { name: "Enviar tarefa" });
  fireEvent.click(send);
  expect(screen.getByRole("alert").textContent).toContain("10 caracteres");
  expect(fetch).not.toHaveBeenCalled();
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: "Avalie a empresa." },
  });
  fireEvent.click(send);
  fireEvent.click(send);
  await flush();
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(router.push).toHaveBeenCalledWith("/tasks/run-1");
});

test("explica por que a ativação falhou", async () => {
  respond = () =>
    Response.json(
      { error: { message: "Falta a chave de IA." } },
      { status: 503 },
    );
  render(<StatusButton code="EXEC-001" status="planned" />);
  fireEvent.click(screen.getByRole("button", { name: "Ativar agente" }));
  await flush();
  expect(screen.getByRole("alert").textContent).toBe("Falta a chave de IA.");
  expect(router.refresh).not.toHaveBeenCalled();
});
