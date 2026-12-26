import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { externalSource } from "@/components/agents/external-source";
import type { Integration } from "@/services/api";
import { IntegrationCard } from "./integration-card";

const router = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

let respond: () => Response;
beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => respond()),
  );
});
afterEach(cleanup);

const ibge: Integration = {
  id: "ibge",
  name: "IBGE",
  provides: "Inflação",
  state: "ok",
  enabled: true,
  configured: true,
  key_variable: null,
  key_label: "uma chave",
  cache_seconds: 21600,
  limits: [{ calls: 60, window_seconds: 60, used: 2 }],
  attribution: "Fonte: IBGE",
  terms: "Dados públicos.",
  terms_url: "https://servicodados.ibge.gov.br/api/docs",
  last_success_at: "2026-12-26T12:00:00Z",
  last_failure_at: null,
  last_error: null,
  network_calls_30d: 3,
  cached_calls_30d: 5,
  agents: [],
};

test("testa a fonte e mostra o dado recebido com o endereço de origem", async () => {
  respond = () =>
    Response.json({
      record_id: "1",
      name: "IBGE",
      url: "https://servicodados.ibge.gov.br/api/v3",
      attribution: "Fonte: IBGE",
      fetched_at: "2026-12-26T12:00:00Z",
      published_at: null,
      warnings: [],
      data: { value: 4.82 },
    });
  render(<IntegrationCard integration={ibge} canManage />);
  expect(screen.getByText("2 de 60 no último minuto")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Testar IBGE" }));
  const source = await screen.findByRole("link", { name: "Abrir na fonte" });
  expect(source.getAttribute("href")).toContain("servicodados.ibge.gov.br");
  expect(screen.getByText(/4.82/)).toBeTruthy();
  expect(router.refresh).toHaveBeenCalled();
});

test("mostra a falha do teste", async () => {
  respond = () =>
    Response.json(
      { error: { message: "IBGE está com problemas agora." } },
      { status: 502 },
    );
  render(<IntegrationCard integration={ibge} canManage />);
  fireEvent.click(screen.getByRole("button", { name: "Testar IBGE" }));
  expect(
    await screen.findByText("IBGE está com problemas agora."),
  ).toBeTruthy();
});

test("desliga a fonte", async () => {
  respond = () => Response.json({ enabled: false });
  render(<IntegrationCard integration={ibge} canManage />);
  fireEvent.click(screen.getByRole("button", { name: "Desligar IBGE" }));
  await waitFor(() => expect(router.refresh).toHaveBeenCalled());
  const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
  expect(path).toBe("/api/v1/integrations/ibge");
  expect(init?.body).toBe('{"enabled":false}');
});

test("sem chave, explica o que fazer e não oferece ações", () => {
  render(
    <IntegrationCard
      integration={{
        ...ibge,
        state: "not_configured",
        configured: false,
        key_variable: "NEWS_API_KEY",
      }}
      canManage
    />,
  );
  expect(screen.getByText("Falta configurar")).toBeTruthy();
  expect(screen.getByText("NEWS_API_KEY")).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});

test("quem não administra só vê o estado", () => {
  render(<IntegrationCard integration={ibge} canManage={false} />);
  expect(screen.getByText("Funcionando")).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});

test("só reconhece uma origem externa com endereço https", () => {
  const source = {
    name: "IBGE",
    url: "https://servicodados.ibge.gov.br/",
    fetched_at: "2026-12-26T12:00:00Z",
    stale: false,
  };
  expect(externalSource({ source })?.name).toBe("IBGE");
  expect(
    externalSource({ source: { ...source, url: "javascript:alert(1)" } }),
  ).toBeNull();
  for (const other of [null, "texto", [], {}, { source: "pedido" }])
    expect(externalSource(other)).toBeNull();
});
