import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import WorkspaceError from "./error";

test("tentar de novo refaz a leitura no servidor, não só o desenho da tela", () => {
  const props = { error: new Error("falha"), reset: vi.fn(), retry: vi.fn() };
  render(<WorkspaceError {...props} />);
  fireEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
  expect(props.retry).toHaveBeenCalledOnce();
  expect(props.reset).not.toHaveBeenCalled();
});
