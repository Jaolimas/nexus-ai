import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { MfaPanel } from "./mfa-panel";

const router = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
afterEach(cleanup);

const off = { enabled_at: null, recovery_codes_left: 0, mandatory: false };

test("vai da senha ao QR code e mostra os códigos uma vez", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValueOnce(
        Response.json({
          secret: "ABCDEFGH",
          uri: "otpauth://x",
          qr: ["10", "01"],
        }),
      )
      .mockResolvedValueOnce(
        Response.json({ recovery_codes: ["AAAAA-BBBBB", "CCCCC-DDDDD"] }),
      ),
  );
  render(<MfaPanel state={off} />);
  fireEvent.change(screen.getByLabelText("Sua senha"), {
    target: { value: "senha" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Continuar" }));
  expect(await screen.findByRole("img", { name: /QR code/ })).toBeTruthy();
  expect(screen.getByText("ABCD EFGH")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Código do aplicativo"), {
    target: { value: "123456" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Ligar segundo fator" }));
  expect(await screen.findByText("AAAAA-BBBBB")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Já guardei" }));
  await waitFor(() => expect(router.refresh).toHaveBeenCalled());
  expect(screen.queryByText("AAAAA-BBBBB")).toBeNull();
});

test("não oferece desligar quando é obrigatório", () => {
  render(
    <MfaPanel
      state={{
        enabled_at: "2026-12-26T12:00:00Z",
        recovery_codes_left: 1,
        mandatory: true,
      }}
    />,
  );
  expect(screen.getByText(/Resta 1 código/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Desligar" })).toBeNull();
});
