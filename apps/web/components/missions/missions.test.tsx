import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { AgentRef, MissionDetail } from "@/services/api";
import { MissionForm } from "./mission-board";
import { MissionView } from "./mission-view";

const router = vi.hoisted(() => ({ replace: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const agent = (code: string, name: string): AgentRef => ({
  code,
  name,
  role: "executive",
  status: "active",
});

const waiting: MissionDetail = {
  id: "m1",
  title: "Blog da empresa",
  workflow: null,
  objective: "Decida se devemos abrir um blog.",
  status: "awaiting_approval",
  message: null,
  created_at: "2026-12-26T12:00:00Z",
  finished_at: null,
  estimated_cost_usd: "0.10",
  budget_usd: "1.50",
  confidential: false,
  cancel_requested: false,
  plan_version: 2,
  plan_summary: "Ver o custo e decidir.",
  plan_limitations: [],
  plan_review: {
    approved: false,
    summary: "Falta prazo.",
    changes: ["Inclua o prazo."],
  },
  tasks: [
    {
      key: "T1",
      title: "Levantar o custo",
      description: "Levante o custo do blog.",
      agent: agent("EXEC-003", "CFO Agent"),
      depends_on: [],
      acceptance_criteria: ["Diz o custo"],
      required: true,
      status: "pending",
      error_message: null,
      deliveries: [],
    },
  ],
  report: null,
  report_run_id: null,
  actions: [],
  events: [
    {
      id: 1,
      kind: "created",
      message: "Missão criada.",
      created_at: "2026-12-26T12:00:00Z",
    },
  ],
};

const finished: MissionDetail = {
  ...waiting,
  status: "partial",
  message: "Não concluídas: T2.",
  finished_at: "2026-12-26T12:03:00Z",
  tasks: [
    {
      ...waiting.tasks[0]!,
      status: "completed",
      deliveries: [
        {
          run_id: "r1",
          version: 1,
          status: "completed",
          summary: "Custa pouco.",
          error_message: null,
          review: {
            run_id: "r2",
            reviewer: agent("EXEC-004", "Chief of Staff"),
            approved: true,
            summary: "Bem fundamentado.",
            criteria: [{ number: 1, met: true, note: "Custo citado." }],
          },
        },
      ],
    },
  ],
  report: {
    summary: "Abra o blog.",
    structured_result: {
      findings: [
        { statement: "O custo é baixo.", kind: "fact", sources: ["T1"] },
      ],
      recommendations: [],
    },
    proposed_actions: [],
    confidence: 0.8,
    limitations: [],
  },
};

let notify: () => void;
class FakeEventSource {
  onmessage: (() => void) | null = null;
  constructor(readonly url: string) {
    notify = () => this.onmessage?.();
  }
  close() {}
}

let respond: () => Response;
const calls = () => vi.mocked(fetch).mock.calls;
beforeEach(() => {
  vi.useFakeTimers();
  vi.clearAllMocks();
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => respond()),
  );
  vi.stubGlobal("EventSource", FakeEventSource);
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});
const flush = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));

test("mostra o plano com as ressalvas e envia a decisão sobre a versão lida", async () => {
  respond = () => Response.json(waiting);
  render(<MissionView id="m1" />);
  await flush();
  expect(screen.getByRole("status").textContent).toBe("Espera a sua decisão");
  expect(screen.getByText("Inclua o prazo.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Pedir mudanças" }));
  expect(screen.getByRole("alert").textContent).toBe(
    "Diga o que precisa mudar no plano.",
  );
  expect(calls()).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "Aprovar plano" }));
  fireEvent.click(screen.getByRole("button", { name: "Aprovar plano" }));
  await flush();
  const sent = calls().filter(([url]) =>
    String(url).endsWith("/plan-decision"),
  );
  expect(sent).toHaveLength(1);
  expect(JSON.parse(String(sent[0]![1]?.body))).toMatchObject({
    action: "approve",
    plan_version: 2,
  });
});

test("atualiza na hora em que o servidor avisa e liga cada fato à sua tarefa", async () => {
  respond = () => Response.json(waiting);
  render(<MissionView id="m1" />);
  await flush();
  respond = () => Response.json(finished);
  act(() => notify());
  await flush();
  expect(screen.getByRole("status").textContent).toBe("Concluída em parte");
  expect(screen.getByText("Não concluídas: T2.")).toBeTruthy();
  expect(
    screen.getByRole("link", { name: "tarefa 1" }).getAttribute("href"),
  ).toBe("#T1");
  expect(screen.getByText("Chief of Staff aprovou")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Aprovar plano" })).toBeNull();
});

test("uma missão interrompida diz o motivo e pode ser retomada", async () => {
  const stopped = {
    ...waiting,
    status: "interrupted",
    message: "O limite de gasto da missão acabou.",
    tasks: [{ ...waiting.tasks[0]!, status: "running" }],
  };
  respond = () => Response.json(stopped);
  render(<MissionView id="m1" />);
  await flush();
  expect(screen.getByText("Parada")).toBeTruthy();
  fireEvent.change(screen.getByRole("spinbutton"), {
    target: { value: "2.00" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Retomar missão" }));
  await flush();
  const sent = calls().find(([url]) => String(url).endsWith("/resume"));
  expect(JSON.parse(String(sent![1]?.body))).toEqual({ budget_usd: "2.00" });
});

test("cria a missão uma vez, com o limite escolhido", async () => {
  respond = () => Response.json({ id: "m1" }, { status: 202 });
  render(<MissionForm defaultBudget="1.50" />);
  const send = screen.getByRole("button", { name: "Criar missão" });
  fireEvent.click(send);
  expect(screen.getByRole("alert").textContent).toContain("20 caracteres");
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: waiting.objective },
  });
  fireEvent.click(send);
  fireEvent.click(send);
  await flush();
  expect(calls()).toHaveLength(1);
  expect(JSON.parse(String(calls()[0]![1]?.body)).budget_usd).toBe("1.50");
  expect(router.push).toHaveBeenCalledWith("/missions/m1");
});
