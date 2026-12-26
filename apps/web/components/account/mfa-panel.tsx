"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { useAction } from "@/hooks/use-action";
import { dateTime } from "@/lib/format";
import { api, type MfaSetup, type MfaState } from "@/services/api";
import { QrCode } from "./qr-code";

const labelStyle = "text-[15px] font-medium";

function PasswordField() {
  return (
    <label className={labelStyle}>
      Sua senha
      <Input
        className="mt-1.5"
        name="password"
        type="password"
        autoComplete="current-password"
        maxLength={128}
        required
      />
    </label>
  );
}

function CodeField({ label }: { label: string }) {
  return (
    <label className={labelStyle}>
      {label}
      <Input
        className="mt-1.5"
        name="code"
        autoComplete="one-time-code"
        minLength={6}
        maxLength={20}
        required
      />
    </label>
  );
}

function ActionForm({
  children,
  submitLabel,
  onSubmit,
  onCancel,
}: {
  children: React.ReactNode;
  submitLabel: string;
  onSubmit: (form: FormData) => Promise<unknown>;
  onCancel?: () => void;
}) {
  const { busy, error, run } = useAction(() => undefined);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void run(() => onSubmit(form));
  }
  return (
    <form onSubmit={submit} className="grid max-w-sm gap-5">
      {children}
      <p role="alert" className="text-[15px] text-danger empty:hidden">
        {error}
      </p>
      <div className="flex flex-wrap gap-3">
        <Button type="submit" variant="primary" aria-disabled={busy}>
          {submitLabel}
        </Button>
        {onCancel ? (
          <Button variant="ghost" onClick={onCancel}>
            Voltar
          </Button>
        ) : null}
      </div>
    </form>
  );
}

function RecoveryCodes({
  codes,
  onDone,
}: {
  codes: string[];
  onDone: () => void;
}) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(codes.join("\n"));
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }
  return (
    <div className="grid gap-5">
      <div>
        <h3 className="font-semibold">Guarde estes códigos agora</h3>
        <p className="mt-1 max-w-[65ch] leading-relaxed text-muted">
          Cada um entra no lugar do aplicativo uma única vez, se você perder o
          celular. Eles não aparecem de novo.
        </p>
      </div>
      <ul className="grid max-w-sm grid-cols-2 gap-x-6 gap-y-2 rounded-xl bg-fill p-4 tabular-nums">
        {codes.map((code) => (
          <li key={code}>{code}</li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-3">
        <Button variant="primary" onClick={onDone}>
          Já guardei
        </Button>
        <Button onClick={copy}>
          {copied ? "Códigos copiados" : "Copiar códigos"}
        </Button>
      </div>
    </div>
  );
}

function Setup({ onCodes }: { onCodes: (codes: string[]) => void }) {
  const [setup, setSetup] = useState<MfaSetup | null>(null);
  if (!setup)
    return (
      <ActionForm
        submitLabel="Continuar"
        onSubmit={async (form) =>
          setSetup(await api.startMfa(String(form.get("password"))))
        }
      >
        <PasswordField />
      </ActionForm>
    );
  return (
    <div className="grid gap-6">
      <p className="max-w-[65ch] leading-relaxed text-muted">
        Leia a imagem com um aplicativo autenticador, como Google Authenticator,
        Microsoft Authenticator ou 1Password. Depois digite o código que ele
        mostrar.
      </p>
      <QrCode rows={setup.qr} label="QR code para o aplicativo autenticador" />
      <p className="max-w-[65ch] leading-relaxed text-muted">
        Sem câmera? Digite esta chave no aplicativo:{" "}
        <span className="text-ink">
          {setup.secret.match(/.{1,4}/g)?.join(" ")}
        </span>
      </p>
      <ActionForm
        submitLabel="Ligar segundo fator"
        onSubmit={async (form) =>
          onCodes(
            (await api.confirmMfa(String(form.get("code")))).recovery_codes,
          )
        }
      >
        <CodeField label="Código do aplicativo" />
      </ActionForm>
    </div>
  );
}

function Manage({
  state,
  onCodes,
  onChanged,
}: {
  state: MfaState & { enabled_at: string };
  onCodes: (codes: string[]) => void;
  onChanged: () => void;
}) {
  const [doing, setDoing] = useState<"codes" | "disable" | null>(null);
  if (doing)
    return (
      <ActionForm
        key={doing}
        submitLabel={
          doing === "codes" ? "Gerar novos códigos" : "Desligar segundo fator"
        }
        onCancel={() => setDoing(null)}
        onSubmit={async (form) => {
          const password = String(form.get("password"));
          const code = String(form.get("code"));
          if (doing === "codes") {
            const renewed = await api.renewRecoveryCodes(password, code);
            setDoing(null);
            onCodes(renewed.recovery_codes);
          } else {
            await api.disableMfa(password, code);
            onChanged();
          }
        }}
      >
        <p className="leading-relaxed text-muted">
          {doing === "codes"
            ? "Os códigos de recuperação antigos deixam de valer."
            : "Sua conta volta a depender só da senha."}
        </p>
        <PasswordField />
        <CodeField label="Código do aplicativo ou de recuperação" />
      </ActionForm>
    );
  return (
    <div className="grid gap-4">
      <p className="leading-relaxed">
        <span className="font-medium text-success">Ligado</span> desde{" "}
        {dateTime.format(new Date(state.enabled_at))}.{" "}
        {state.recovery_codes_left === 1
          ? "Resta 1 código de recuperação."
          : `Restam ${state.recovery_codes_left} códigos de recuperação.`}
      </p>
      <div className="flex flex-wrap gap-3">
        <Button onClick={() => setDoing("codes")}>Gerar novos códigos</Button>
        {state.mandatory ? null : (
          <Button variant="ghost" onClick={() => setDoing("disable")}>
            Desligar
          </Button>
        )}
      </div>
    </div>
  );
}

export function MfaPanel({ state }: { state: MfaState }) {
  const router = useRouter();
  const [codes, setCodes] = useState<string[] | null>(null);
  if (codes)
    return (
      <RecoveryCodes
        codes={codes}
        onDone={() => {
          setCodes(null);
          router.refresh();
        }}
      />
    );
  if (state.enabled_at)
    return (
      <Manage
        state={{ ...state, enabled_at: state.enabled_at }}
        onCodes={setCodes}
        onChanged={() => router.refresh()}
      />
    );
  return <Setup onCodes={setCodes} />;
}
