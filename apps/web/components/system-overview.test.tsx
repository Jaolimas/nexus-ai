import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { SystemOverview } from "./system-overview";

const router = vi.hoisted(() => ({ replace: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const status = (redis: "ok" | "down") => ({
  environment: "test",
  version: "0.1.0",
  checked_at: "2026-12-25T12:00:00Z",
  components: [
    {
      id: "postgres",
      status: "ok",
      latency_ms: 1.2,
      detail: "PostgreSQL 18.6",
    },
    {
      id: "redis",
      status: redis,
      latency_ms: null,
      detail: "Não respondeu à verificação",
    },
  ],
});

let respond: () => Response;

beforeEach(() => {
  vi.useFakeTimers();
  router.replace.mockClear();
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

test("mostra a falha e se recupera sozinho", async () => {
  let redis: "ok" | "down" = "down";
  respond = () => Response.json(status(redis));
  render(<SystemOverview />);
  await flush();
  expect(screen.getByRole("status").textContent).toBe(
    "Um componente não está respondendo.",
  );
  expect(screen.getByText("Fora do ar")).toBeTruthy();
  redis = "ok";
  await flush(10_000);
  expect(screen.getByRole("status").textContent).toBe(
    "Todos os componentes estão respondendo.",
  );
});

test("mantém a última leitura e avisa que está desatualizada", async () => {
  respond = () => Response.json(status("ok"));
  render(<SystemOverview />);
  await flush();
  respond = () =>
    Response.json(
      { error: { message: "O banco não respondeu." } },
      { status: 503 },
    );
  await flush(10_000);
  expect(screen.getByRole("alert").textContent).toContain(
    "Os dados abaixo são das",
  );
  expect(screen.getByText("Banco de dados")).toBeTruthy();
  expect(screen.getByRole("status").textContent).toBe(
    "O estado atual é desconhecido.",
  );
  expect(screen.queryByText("Disponível")).toBeNull();
});

test("volta ao login quando a sessão termina", async () => {
  respond = () =>
    Response.json({ error: { message: "Sessão" } }, { status: 401 });
  render(<SystemOverview />);
  await flush();
  expect(router.replace).toHaveBeenCalledWith("/login");
});

test("explica quando falta permissão", async () => {
  respond = () =>
    Response.json({ error: { message: "Negado" } }, { status: 403 });
  render(<SystemOverview />);
  await flush();
  expect(screen.getByText("Você não tem acesso a esta área")).toBeTruthy();
});
