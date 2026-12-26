"use client";

import { useState } from "react";
import { dayOf, endOfDay } from "@/components/knowledge/document-fields";
import { Button } from "@/components/ui/button";
import { Input, Select, Textarea } from "@/components/ui/field";
import { Labeled } from "@/components/ui/labeled";
import { useAction } from "@/hooks/use-action";
import { memoryKindNames } from "@/lib/format";
import type {
  AgentRef,
  Department,
  Memory,
  MemoryFields,
  MemoryKind,
  MemoryScope,
} from "@/services/api";

const kindHints: Record<MemoryKind, string> = {
  preference: "Como o trabalho deve ser feito. Vai em todas as tarefas.",
  decision: "Algo que a empresa já decidiu. Vai quando combina com o pedido.",
  fact: "Uma informação confirmada. Vai quando combina com o pedido.",
  learning: "O que funcionou ou não. Vai quando combina com o pedido.",
};

export function MemoryForm({
  initial,
  departments,
  agents,
  submit,
  onDone,
  onCancel,
}: {
  initial?: Memory;
  departments: Department[];
  agents: AgentRef[];
  submit: (fields: MemoryFields) => Promise<unknown>;
  onDone: () => void;
  onCancel: () => void;
}) {
  const [kind, setKind] = useState<MemoryKind>(initial?.kind ?? "preference");
  const [scope, setScope] = useState<MemoryScope>(initial?.scope ?? "company");
  const { busy, error, setError, run } = useAction(onDone);
  // Um agente pausado continua dono da própria memória.
  const owners =
    initial?.agent && !agents.some(({ code }) => code === initial.agent?.code)
      ? [...agents, initial.agent]
      : agents;
  const target =
    initial?.agent?.code ??
    departments.find(({ name }) => name === initial?.department)?.code;

  function save(form: HTMLFormElement) {
    const data = new FormData(form);
    const text = (name: string) => String(data.get(name) ?? "").trim();
    const fields: MemoryFields = {
      content: text("content"),
      kind,
      scope,
      target: scope === "company" ? null : text("target"),
      reason: text("reason"),
      expires_at: endOfDay(text("expires_on")),
    };
    if (fields.content.length < 10)
      return setError("Escreva a memória com pelo menos 10 caracteres.");
    if (fields.reason.length < 3)
      return setError("Diga de onde isto vem ou por que vale.");
    void run(() => submit(fields));
  }

  return (
    <form
      noValidate
      className="grid grid-cols-1 gap-5"
      onSubmit={(event) => {
        event.preventDefault();
        save(event.currentTarget);
      }}
    >
      <Labeled
        label="O que lembrar"
        hint="Não inclua senhas nem dados pessoais."
      >
        <Textarea
          name="content"
          rows={3}
          maxLength={600}
          defaultValue={initial?.content}
          autoFocus
        />
      </Labeled>
      <div className="grid gap-4 sm:grid-cols-2">
        <Labeled label="Tipo" hint={kindHints[kind]}>
          <Select
            value={kind}
            onChange={(event) => setKind(event.target.value as MemoryKind)}
          >
            {Object.entries(memoryKindNames).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </Labeled>
        <Labeled label="Quem lembra">
          <Select
            value={scope}
            onChange={(event) => setScope(event.target.value as MemoryScope)}
          >
            <option value="company">Toda a empresa</option>
            <option value="department">Um departamento</option>
            <option value="agent">Um agente</option>
          </Select>
        </Labeled>
        {scope === "company" ? null : (
          <Labeled label={scope === "agent" ? "Agente" : "Departamento"}>
            <Select key={scope} name="target" defaultValue={target}>
              {(scope === "agent" ? owners : departments).map(
                ({ code, name }) => (
                  <option key={code} value={code}>
                    {name}
                  </option>
                ),
              )}
            </Select>
          </Labeled>
        )}
        <Labeled label="Vale até (opcional)">
          <Input
            type="date"
            name="expires_on"
            defaultValue={dayOf(initial?.expires_at ?? null)}
          />
        </Labeled>
      </div>
      <Labeled label="Origem ou motivo">
        <Input name="reason" maxLength={500} defaultValue={initial?.reason} />
      </Labeled>
      {error ? (
        <p role="alert" className="text-danger">
          {error}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-3">
        <Button type="submit" variant="primary" aria-disabled={busy}>
          {initial ? "Salvar e usar" : "Salvar memória"}
        </Button>
        <Button variant="ghost" onClick={onCancel}>
          Voltar
        </Button>
      </div>
    </form>
  );
}
