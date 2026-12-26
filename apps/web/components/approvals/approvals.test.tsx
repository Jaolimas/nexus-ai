import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { Approval, ApprovalCenter as Center } from "@/services/api";
import { ApprovalCard } from "./approval-card";
import { ApprovalCenter } from "./approval-center";
import { ApprovalSummary } from "./approval-summary";

const router = vi.hoisted(() => ({ replace: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const item: Approval = {
  id: "a1",
  agent: {
    code: "EXEC-001",
    name: "CEO",
    role: "executive",
    status: "active",
  },
  run_id: "r1",
  mission_id: null,
  action_type: "send_email",
  action_label: "Enviar e-mail",
  description: "Avisar a Ana",
  reason: "A pessoa pediu.",
  destination: "ana@example.test",
  subject: "Plano",
  content: "Olá, Ana.",
  content_clipped: false,
  route: "nexus@example.test, por smtp.example.test",
  payload_hash: "h".repeat(64),
  risk: "medium",
  risk_reasons: [],
  consequence: "O e-mail não pode ser desfeito.",
  status: "pending",
  revised: false,
  created_at: "2026-12-26T12:00:00Z",
  expires_at: "2026-12-29T12:00:00Z",
  decided_by: null,
  decided_at: null,
  comment: null,
  outcome: null,
};

let respond: (path: string, init?: RequestInit) => Response;
const sent = (path: string) => {
  const call = vi.mocked(fetch).mock.calls.find(([url]) => url === path);
  return call ? JSON.parse(String(call[1]?.body)) : undefined;
};
beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => respond(path, init)),
  );
});
afterEach(cleanup);

test("mostra o que será enviado e aprova exatamente o que está na tela", async () => {
  const done = vi.fn();
  respond = () => Response.json({ ...item, status: "executed" });
  render(<ApprovalCard item={item} onDone={done} />);
  for (const text of ["ana@example.test", "Plano", "Olá, Ana.", "Risco médio"])
    expect(screen.getByText(text)).toBeTruthy();
  expect(screen.getByText(item.consequence)).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Justificativa (opcional)"), {
    target: { value: "Pode enviar" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Aprovar e enviar" }));
  await waitFor(() => expect(done).toHaveBeenCalled());
  expect(sent("/api/v1/approvals/a1/approve")).toEqual({
    payload_hash: item.payload_hash,
    comment: "Pode enviar",
    accept_high_risk: false,
  });
});

test("risco alto só passa depois da confirmação", async () => {
  respond = () => Response.json(item);
  render(
    <ApprovalCard
      item={{ ...item, risk: "high", risk_reasons: ["Tem CPF."] }}
      onDone={vi.fn()}
    />,
  );
  expect(screen.getByText("Tem CPF.")).toBeTruthy();
  const approve = screen.getByRole("button", { name: "Aprovar e enviar" });
  fireEvent.click(approve);
  expect(screen.getByRole("alert").textContent).toContain("risco alto");
  expect(fetch).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(approve);
  await waitFor(() =>
    expect(sent("/api/v1/approvals/a1/approve")?.accept_high_risk).toBe(true),
  );
});

test("sem configuração ou permissão não oferece aprovar", () => {
  const { rerender } = render(
    <ApprovalCard item={item} problem="Falta SMTP_HOST." onDone={vi.fn()} />,
  );
  expect(screen.getByText(/Falta SMTP_HOST/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: /Aprovar/ })).toBeNull();
  expect(screen.getByRole("button", { name: "Recusar" })).toBeTruthy();
  rerender(<ApprovalCard item={item} canDecide={false} onDone={vi.fn()} />);
  expect(screen.queryByRole("button")).toBeNull();
});

test("corrigir envia o pedido novo e mostra o erro ao lado", async () => {
  const done = vi.fn();
  respond = () =>
    Response.json({ error: { message: "endereço inválido" } }, { status: 422 });
  render(<ApprovalCard item={item} onDone={done} />);
  fireEvent.click(screen.getByRole("button", { name: "Corrigir" }));
  fireEvent.change(screen.getByLabelText(/^Para/), {
    target: { value: "bia@example.test" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Salvar correção" }));
  expect((await screen.findByRole("alert")).textContent).toBe(
    "endereço inválido",
  );
  expect(sent("/api/v1/approvals/a1/revise").destination).toBe(
    "bia@example.test",
  );
  respond = () => Response.json({ ...item, id: "a2" });
  fireEvent.click(screen.getByRole("button", { name: "Salvar correção" }));
  await waitFor(() => expect(done).toHaveBeenCalled());
});

test("o histórico carrega o texto inteiro só quando pedem", async () => {
  respond = () => Response.json({ ...item, content: "Texto inteiro." });
  render(
    <ApprovalSummary
      item={{
        ...item,
        status: "expired",
        content: "Texto",
        content_clipped: true,
      }}
      onRevised={vi.fn()}
    />,
  );
  expect(screen.getByText("Venceu")).toBeTruthy();
  expect(fetch).not.toHaveBeenCalled();
  fireEvent.click(screen.getByText("Refazer pedido"));
  const field = await screen.findByRole("textbox", { name: "Conteúdo" });
  expect((field as HTMLTextAreaElement).value).toBe("Texto inteiro.");
});

test("a central mostra o resultado real depois da decisão", async () => {
  const center: Center = {
    pending: [item],
    history: [],
    policies: [
      {
        action_type: "send_email",
        label: "Enviar e-mail",
        enabled: true,
        problem: null,
        route: item.route,
        max_content: 20000,
      },
    ],
    always_blocked: ["Pagamento ou transferência"],
  };
  const failed: Approval = {
    ...item,
    status: "failed",
    outcome: "O servidor recusou a senha.",
  };
  respond = (path) =>
    path.endsWith("/approve")
      ? Response.json(failed)
      : Response.json(
          sent("/api/v1/approvals/a1/approve")
            ? { ...center, pending: [], history: [failed] }
            : center,
        );
  render(<ApprovalCenter canDecide canManage={false} />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Aprovar e enviar" }),
  );
  await screen.findByText("Nada espera a sua decisão");
  expect(screen.getByRole("status").textContent).toContain(
    "O servidor recusou a senha.",
  );
  expect(screen.getByText(/pagamento ou transferência/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: /Desligar/ })).toBeNull();
});
