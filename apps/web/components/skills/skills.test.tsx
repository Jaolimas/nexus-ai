import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { AgentSkills } from "./agent-skills";
import { SkillDocs } from "./skill-docs";
import { SkillTrial } from "./skill-trial";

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

const example = { arguments: { value: 7 }, texts: { pedido: "Demonstração." } };
const sent = () =>
  JSON.parse(vi.mocked(fetch).mock.calls[0]?.[1]?.body as string);

test("executa com os dados da tela e avisa sobre números sem origem", async () => {
  respond = () =>
    Response.json({
      version: 1,
      result: { total: 7, notes: ["Não calcula impostos."] },
      unverified: { numbers: [7.5], from_premises: [], note: "" },
    });
  render(<SkillTrial code="budget_analysis" example={example} />);
  fireEvent.click(screen.getByRole("button", { name: "Executar skill" }));
  expect(await screen.findByText("Não calcula impostos.")).toBeTruthy();
  expect(screen.getByText(/não estão no texto: 7,5/)).toBeTruthy();
  expect(sent()).toEqual({ arguments: { value: 7 }, text: "Demonstração." });
});

test("explica um JSON inválido sem chamar o servidor", () => {
  render(<SkillTrial code="budget_analysis" example={example} />);
  fireEvent.change(screen.getByLabelText("Entrada, em JSON"), {
    target: { value: "{" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Executar skill" }));
  expect(screen.getByRole("alert").textContent).toContain("JSON válido");
  expect(fetch).not.toHaveBeenCalled();
});

const skill = {
  code: "budget_analysis",
  name: "Análise orçamentária",
  description: "Compara.",
  enabled: true,
};

test("desliga uma skill do agente", async () => {
  respond = () => Response.json({ enabled: false });
  render(<AgentSkills code="EXEC-003" skills={[skill]} canManage />);
  fireEvent.click(
    screen.getByRole("button", { name: "Desligar Análise orçamentária" }),
  );
  await waitFor(() => expect(router.refresh).toHaveBeenCalledTimes(1));
  expect(vi.mocked(fetch).mock.calls[0]?.[0]).toBe(
    "/api/v1/agents/EXEC-003/skills/budget_analysis",
  );
  expect(sent()).toEqual({ enabled: false });
});

test("quem não administra só vê a situação", () => {
  render(
    <AgentSkills
      code="EXEC-003"
      skills={[{ ...skill, enabled: false }]}
      canManage={false}
    />,
  );
  expect(screen.getByText("Desligada")).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});

test("mostra a documentação em seções", () => {
  render(
    <SkillDocs
      markdown={
        "# Nome\n\n## Finalidade\n\nCalcular.\n\n## Processo\n\n1. Lê `pedido`.\n2. Soma.\n"
      }
    />,
  );
  expect(screen.getByRole("heading", { name: "Finalidade" })).toBeTruthy();
  expect(screen.getAllByRole("listitem")).toHaveLength(2);
  expect(screen.getByText("pedido").tagName).toBe("CODE");
});
