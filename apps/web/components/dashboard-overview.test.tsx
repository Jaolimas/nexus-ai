import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { AgentStatus, Dashboard } from "@/services/api";
import { DashboardOverview } from "./dashboard-overview";

vi.mock("next/navigation", () => {
  const router = { replace: vi.fn() };
  return { useRouter: () => router };
});

const dashboard = (
  status: AgentStatus,
  changes: Partial<Dashboard> = {},
): Dashboard => ({
  generated_at: "2026-12-25T12:00:00Z",
  pending_approvals: 2,
  departments: [
    {
      code: "EXEC",
      name: "Executivo",
      description: "",
      lead: null,
      agents: [
        { code: "EXEC-001", name: "CEO Agent", role: "executive", status },
        {
          code: "EXEC-002",
          name: "COO Agent",
          role: "executive",
          status: "planned",
        },
      ],
    },
  ],
  missions: [
    {
      id: "m1",
      title: "Abrir o blog",
      status: "awaiting_approval",
      workflow: null,
      created_at: "2026-12-25T12:00:00Z",
      finished_at: null,
      estimated_cost_usd: "0.1",
    },
  ],
  components: [{ id: "redis", status: "ok", latency_ms: 1, detail: "" }],
  recent_activity: [
    {
      id: "1",
      actor_type: "user",
      event_type: "auth.login",
      entity_type: null,
      entity_id: null,
      details: {},
      actor_name: null,
      created_at: "2026-12-25T12:00:00Z",
    },
  ],
  ...changes,
});

let respond: () => Response;
beforeEach(() => {
  vi.useFakeTimers();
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

test("atualiza sozinho quando um agente é ativado", async () => {
  respond = () => Response.json(dashboard("planned"));
  render(<DashboardOverview />);
  await flush();
  expect(screen.getByRole("status").textContent).toContain(
    "ainda nenhum agente em atividade",
  );
  expect(
    screen.getByRole("link", { name: "CEO Agent, previsto" }),
  ).toBeTruthy();
  expect(screen.getByRole("link", { name: "Abrir o blog" })).toBeTruthy();
  expect(screen.getByText("Espera a sua decisão")).toBeTruthy();
  expect(screen.getByText("2 ações esperam a sua decisão")).toBeTruthy();
  respond = () => Response.json(dashboard("active"));
  await flush(10_000);
  expect(screen.getByRole("status").textContent).toBe(
    "1 agente está em atividade, de 2 cargos.",
  );
  expect(screen.getByRole("link", { name: "CEO Agent, ativo" })).toBeTruthy();
});

test("não apresenta uma leitura antiga do sistema como atual", async () => {
  respond = () => Response.json(dashboard("planned"));
  render(<DashboardOverview />);
  await flush();
  expect(screen.getByText("1 componente disponível")).toBeTruthy();
  respond = () =>
    Response.json(
      { error: { message: "O banco não respondeu." } },
      { status: 503 },
    );
  await flush(10_000);
  expect(screen.getByRole("alert").textContent).toContain("podem ter mudado");
  expect(screen.queryByText("1 componente disponível")).toBeNull();
});

test("diz o que o papel não permite ver", async () => {
  respond = () =>
    Response.json(
      dashboard("planned", { components: null, recent_activity: null }),
    );
  render(<DashboardOverview />);
  await flush();
  expect(
    screen.getByText("Seu papel não permite ver a auditoria."),
  ).toBeTruthy();
  expect(
    screen.getByText("Seu papel não permite ver o estado do sistema."),
  ).toBeTruthy();
});
