import { expect, test } from "vitest";
import { contentSecurityPolicy } from "./proxy";

test("em produção só roda script com o número da resposta", () => {
  const policy = contentSecurityPolicy("abc", false);
  expect(policy).toContain("script-src 'self' 'nonce-abc' 'strict-dynamic';");
  expect(policy).not.toContain("unsafe-eval");
  expect(policy).not.toContain("ws:");
  expect(policy).toContain("frame-ancestors 'none'");
});
