"use client";

import { useId, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/field";
import { api, type Approval } from "@/services/api";

/** Corrigir cria outro pedido, com outro prazo. Nada é executado aqui. */
export function RevisionForm({
  item,
  onSaved,
  onCancel,
}: {
  item: Approval;
  onSaved: (fresh: Approval) => void;
  onCancel: () => void;
}) {
  const id = useId();
  const [values, setValues] = useState({
    destination: item.destination,
    subject: item.subject,
    content: item.content,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const change =
    (name: keyof typeof values) => (event: { target: { value: string } }) =>
      setValues((previous) => ({ ...previous, [name]: event.target.value }));
  const label = "mb-1.5 block font-medium";

  async function save() {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      onSaved(await api.revise(item.id, values));
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Não foi possível salvar.",
      );
      setBusy(false);
    }
  }

  return (
    <form
      noValidate
      className="grid grid-cols-1 gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      {item.action_type === "send_message" ? null : (
        <div>
          <label htmlFor={`${id}-to`} className={label}>
            {item.action_type === "save_file"
              ? "Nome do arquivo"
              : "Para (separe os e-mails por vírgula)"}
          </label>
          <Input
            id={`${id}-to`}
            value={values.destination}
            onChange={change("destination")}
            autoFocus
          />
        </div>
      )}
      {item.action_type === "send_email" ? (
        <div>
          <label htmlFor={`${id}-subject`} className={label}>
            Assunto
          </label>
          <Input
            id={`${id}-subject`}
            value={values.subject}
            onChange={change("subject")}
          />
        </div>
      ) : null}
      <div>
        <label htmlFor={`${id}-content`} className={label}>
          Conteúdo
        </label>
        <Textarea
          id={`${id}-content`}
          rows={10}
          value={values.content}
          onChange={change("content")}
          autoFocus={item.action_type === "send_message"}
        />
      </div>
      {error ? (
        <p role="alert" className="text-danger">
          {error}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-3">
        <Button type="submit" variant="primary" aria-disabled={busy}>
          Salvar correção
        </Button>
        <Button variant="ghost" onClick={onCancel}>
          Voltar
        </Button>
      </div>
      <p className="text-sm text-muted">
        O pedido corrigido ainda precisa da sua aprovação.
      </p>
    </form>
  );
}
