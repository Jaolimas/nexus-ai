import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { Library, Memory } from "@/services/api";
import { KnowledgeBase } from "./knowledge-base";
import { MemoryBoard } from "./memory-board";

// O mesmo objeto sempre, como no Next: um novo a cada desenho reiniciaria a leitura.
const router = vi.hoisted(() => ({
  replace: vi.fn(),
  push: vi.fn(),
  refresh: vi.fn(),
}));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const finance = {
  code: "FIN",
  name: "Finanças",
  description: "",
  lead: null,
  agents: [],
};
const library: Library = {
  can_manage: true,
  model: { name: "e5", available: false, pending: 1 },
  documents: [
    {
      id: "d1",
      title: "Política de férias",
      source: "RH",
      file_name: "ferias.pdf",
      media_type: "pdf",
      classification: "confidential",
      departments: ["FIN"],
      masked: 0,
      uploaded_by: "Ana",
      created_at: "2026-12-26T12:00:00Z",
      expires_at: null,
      chunks: 3,
      indexed: 0,
    },
  ],
};
const memory: Memory = {
  id: "m1",
  scope: "company",
  agent: null,
  department: null,
  kind: "preference",
  status: "proposed",
  content: "Relatórios em até uma página.",
  reason: "A pessoa pediu.",
  proposed_by: {
    code: "EXEC-001",
    name: "CEO Agent",
    role: "executive",
    status: "active",
  },
  run_id: "r1",
  mission_id: null,
  corrected: false,
  decided_by: null,
  decided_at: null,
  created_at: "2026-12-26T12:00:00Z",
  expires_at: null,
};

let respond: (url: string, init?: RequestInit) => Response;
beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => respond(url, init)),
  );
});
afterEach(cleanup);
const settle = () => act(async () => new Promise((done) => setTimeout(done)));

test("avisa quando a busca usa só palavras e mostra quem lê", async () => {
  respond = () => Response.json(library);
  render(<KnowledgeBase departments={[finance]} />);
  await settle();
  expect(screen.getByText(/download-search-model/)).toBeTruthy();
  expect(screen.getByText("Confidencial: Finanças")).toBeTruthy();
});

test("envia o arquivo com a classificação e os departamentos", async () => {
  const sent: FormData[] = [];
  respond = (_, init) => {
    if (init?.method !== "POST")
      return Response.json({ ...library, documents: [] });
    sent.push(init.body as FormData);
    return Response.json({ id: "d2", masked: 2 }, { status: 201 });
  };
  const { container } = render(<KnowledgeBase departments={[finance]} />);
  await settle();
  const submit = () => fireEvent.submit(container.querySelector("form")!);
  submit();
  expect(screen.getByRole("alert").textContent).toBe("Escolha um arquivo.");

  const file = new File(["texto"], "plano.txt");
  fireEvent.change(screen.getByLabelText(/^Arquivo/), {
    target: { files: [file] },
  });
  fireEvent.change(screen.getByLabelText("Título"), {
    target: { value: "Plano" },
  });
  fireEvent.change(screen.getByLabelText(/^Origem/), {
    target: { value: "Diretoria" },
  });
  fireEvent.change(screen.getByLabelText(/^Classificação/), {
    target: { value: "confidential" },
  });
  fireEvent.click(screen.getByLabelText("Finanças"));
  submit();
  await settle();
  expect(sent[0]!.get("classification")).toBe("confidential");
  expect(sent[0]!.getAll("departments")).toEqual(["FIN"]);
  expect(screen.getByText(/2 dados sensíveis foram trocados/)).toBeTruthy();
});

test("a sugestão de um agente só vale depois da aprovação", async () => {
  const decisions: unknown[] = [];
  respond = (url, init) => {
    if (url.endsWith("/decision")) {
      decisions.push(JSON.parse(String(init?.body)));
      return new Response(null, { status: 204 });
    }
    return Response.json({ can_manage: true, items: [memory] });
  };
  render(<MemoryBoard departments={[]} agents={[]} />);
  await settle();
  expect(screen.getByText("Nenhuma memória em uso")).toBeTruthy();
  expect(screen.getByText(/Sugerida por CEO Agent/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Aprovar" }));
  await settle();
  expect(decisions).toEqual([{ approve: true }]);
});

test("apagar pede confirmação e quem só lê não vê os botões", async () => {
  const methods: string[] = [];
  let canManage = true;
  respond = (_, init) => {
    methods.push(init?.method ?? "GET");
    if (init?.method === "DELETE") return new Response(null, { status: 204 });
    return Response.json({
      can_manage: canManage,
      items: [{ ...memory, status: "active", decided_by: "Ana" }],
    });
  };
  render(<MemoryBoard departments={[]} agents={[]} />);
  await settle();
  fireEvent.click(screen.getByRole("button", { name: "Apagar" }));
  expect(methods).not.toContain("DELETE");
  canManage = false;
  fireEvent.click(screen.getByRole("button", { name: "Apagar agora" }));
  await settle();
  expect(methods).toContain("DELETE");
  expect(screen.queryByRole("button")).toBeNull();
});
