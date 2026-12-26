import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { RequestBox } from "./request-box";

const router = vi.hoisted(() => ({ replace: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
afterEach(cleanup);

const missions = (problem: string | null) => ({
  problem,
  default_budget_usd: "1.50",
  items: [],
});
const open = async (demo: boolean, reply: () => Response) => {
  const fetch = vi.fn(async (_: string, init?: RequestInit) =>
    init?.method === "POST" ? Response.json({ id: "m9" }) : reply(),
  );
  vi.stubGlobal("fetch", fetch);
  render(<RequestBox demo={demo} />);
  await act(async () => {});
  return fetch;
};

test("envia o pedido e abre a missão criada", async () => {
  const fetch = await open(false, () => Response.json(missions(null)));
  fireEvent.change(
    screen.getByRole("textbox", { name: "O que você quer que a equipe faça?" }),
    { target: { value: "Prepare um plano de divulgação para a loja." } },
  );
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Criar missão" }));
  });
  const sent = fetch.mock.calls.find(([, init]) => init?.method === "POST");
  expect(JSON.parse(String(sent?.[1]?.body))).toEqual({
    objective: "Prepare um plano de divulgação para a loja.",
    budget_usd: "1.50",
  });
  expect(router.push).toHaveBeenCalledWith("/missions/m9");
});

test("diz o que falta quando a equipe não está pronta", async () => {
  await open(false, () => Response.json(missions("Falta ativar: CEO Agent.")));
  expect(screen.getByText("Falta ativar: CEO Agent.")).toBeTruthy();
  expect(screen.queryByRole("textbox")).toBeNull();
});

test("na demonstração, mostra um exemplo e não aceita pedido", async () => {
  await open(true, () => Response.json(missions("Demonstração.")));
  expect(screen.getByText(/os agentes não\s+trabalham/)).toBeTruthy();
  expect(screen.queryByRole("textbox")).toBeNull();
});

test("some para quem não pode criar missões", async () => {
  await open(false, () =>
    Response.json({ error: { message: "Sem acesso." } }, { status: 403 }),
  );
  expect(screen.queryByText("O que você quer que a equipe faça?")).toBeNull();
});
