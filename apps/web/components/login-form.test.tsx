import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { LoginForm } from "./login-form";

const router = vi.hoisted(() => ({ replace: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

beforeEach(() => router.replace.mockClear());
afterEach(cleanup);

function submit() {
  fireEvent.change(screen.getByLabelText("E-mail"), {
    target: { value: "a@example.test" },
  });
  fireEvent.change(screen.getByLabelText("Senha"), {
    target: { value: "senha" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
}

test("abre o sistema quando a API aceita o login", async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ id: "1" }));
  vi.stubGlobal("fetch", fetchMock);
  render(<LoginForm />);
  submit();
  await waitFor(() =>
    expect(router.replace).toHaveBeenCalledWith("/dashboard"),
  );
  expect(JSON.parse(fetchMock.mock.calls[0]![1].body)).toEqual({
    email: "a@example.test",
    password: "senha",
  });
});

test("mostra a mensagem da API e permite tentar de novo", async () => {
  const body = {
    error: {
      code: "invalid_credentials",
      message: "E-mail ou senha incorretos.",
    },
  };
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(Response.json(body, { status: 401 })),
  );
  render(<LoginForm />);
  submit();
  expect(
    (await screen.findByText("E-mail ou senha incorretos.")).getAttribute(
      "role",
    ),
  ).toBe("alert");
  expect(
    screen
      .getByRole("button", { name: "Entrar" })
      .getAttribute("aria-disabled"),
  ).toBe("false");
  expect(router.replace).not.toHaveBeenCalled();
});

test("explica quando o servidor está fora", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockRejectedValue(new TypeError("fetch failed")),
  );
  render(<LoginForm />);
  submit();
  expect(await screen.findByText(/Sem contato com o servidor/)).toBeTruthy();
});

test("pede o código só quando a conta tem segundo fator", async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(
      Response.json(
        { error: { code: "mfa_required", message: "Digite o código." } },
        { status: 401 },
      ),
    )
    .mockResolvedValueOnce(Response.json({ id: "1" }));
  vi.stubGlobal("fetch", fetchMock);
  render(<LoginForm />);
  expect(screen.queryByLabelText(/Código do aplicativo/)).toBeNull();
  submit();
  fireEvent.change(await screen.findByLabelText(/Código do aplicativo/), {
    target: { value: "123456" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
  await waitFor(() =>
    expect(router.replace).toHaveBeenCalledWith("/dashboard"),
  );
  expect(JSON.parse(fetchMock.mock.calls[1]![1].body)).toEqual({
    email: "a@example.test",
    password: "senha",
    code: "123456",
  });
});
