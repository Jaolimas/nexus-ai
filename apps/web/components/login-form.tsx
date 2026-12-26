"use client";

import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { api, ApiError } from "@/services/api";

export function LoginForm() {
  const router = useRouter();
  const passwordRef = useRef<HTMLInputElement>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [needsCode, setNeedsCode] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const form = new FormData(event.currentTarget);
    setPending(true);
    setError(null);
    try {
      await api.login(
        String(form.get("email")),
        String(form.get("password")),
        needsCode ? String(form.get("code")) : undefined,
      );
      router.replace("/dashboard");
      router.refresh();
    } catch (cause) {
      setPending(false);
      if (cause instanceof ApiError && cause.code === "mfa_required") {
        setNeedsCode(true);
        return;
      }
      setError(
        cause instanceof ApiError ? cause.message : "Não foi possível entrar.",
      );
      if (!needsCode) passwordRef.current?.select();
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-5">
      <label className="text-[15px] font-medium">
        E-mail
        <Input
          className="mt-1.5"
          name="email"
          type="email"
          autoComplete="username"
          required
          autoFocus
        />
      </label>
      <label className="text-[15px] font-medium">
        Senha
        <Input
          ref={passwordRef}
          className="mt-1.5"
          name="password"
          type="password"
          autoComplete="current-password"
          maxLength={128}
          required
          aria-invalid={error !== null}
          aria-describedby={error ? "login-error" : undefined}
        />
      </label>
      {needsCode ? (
        <label className="text-[15px] font-medium">
          Código do aplicativo autenticador
          <Input
            className="mt-1.5"
            name="code"
            autoComplete="one-time-code"
            minLength={6}
            maxLength={20}
            required
            autoFocus
            aria-describedby="code-help"
          />
          <span
            id="code-help"
            className="mt-1.5 block text-sm font-normal text-muted"
          >
            Sem o celular? Use um dos códigos de recuperação.
          </span>
        </label>
      ) : null}
      <p
        id="login-error"
        role="alert"
        className="text-[15px] text-danger empty:hidden"
      >
        {error}
      </p>
      <Button
        type="submit"
        variant="primary"
        aria-disabled={pending}
        className="min-h-11"
      >
        {pending ? "Entrando…" : "Entrar"}
      </Button>
    </form>
  );
}
