"use client";

import { useState } from "react";
import { Input, Select } from "@/components/ui/field";
import { Labeled } from "@/components/ui/labeled";
import { classificationNames } from "@/lib/format";
import type {
  Classification,
  Department,
  DocumentFields,
} from "@/services/api";

const reach: Record<Classification, string> = {
  internal: "Todos os agentes e as pessoas com acesso aos documentos leem.",
  confidential:
    "Só os agentes dos departamentos escolhidos leem, e só em tarefas pedidas por quem administra os documentos.",
  restricted: "Nenhum agente lê. Só as pessoas que administram os documentos.",
};

/** A data escolhida vale até o fim do dia, no horário de quem escolheu. */
export const endOfDay = (value: string) =>
  value ? new Date(`${value}T23:59:59`).toISOString() : null;

/** `en-CA` escreve a data no formato que o campo de data espera. */
export const dayOf = (value: string | null) =>
  value ? new Date(value).toLocaleDateString("en-CA") : "";

export function readFields(form: HTMLFormElement): DocumentFields {
  const data = new FormData(form);
  const text = (name: string) => String(data.get(name) ?? "").trim();
  return {
    title: text("title"),
    source: text("source"),
    classification: text("classification") as Classification,
    departments: data.getAll("departments").map(String),
    expires_at: endOfDay(text("expires_on")),
  };
}

export function DocumentFieldset({
  initial,
  departments,
}: {
  initial?: DocumentFields;
  departments: Department[];
}) {
  const [classification, setClassification] = useState<Classification>(
    initial?.classification ?? "internal",
  );
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2">
        <Labeled label="Título">
          <Input
            name="title"
            required
            maxLength={200}
            defaultValue={initial?.title}
          />
        </Labeled>
        <Labeled label="Origem" hint="Por exemplo: Diretoria, ata de março.">
          <Input
            name="source"
            required
            maxLength={300}
            defaultValue={initial?.source}
          />
        </Labeled>
        <Labeled label="Classificação" hint={reach[classification]}>
          <Select
            name="classification"
            value={classification}
            onChange={(event) =>
              setClassification(event.target.value as Classification)
            }
          >
            {Object.entries(classificationNames).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </Labeled>
        <Labeled
          label="Válido até (opcional)"
          hint="Depois disso ninguém o encontra, e 30 dias depois o texto é apagado."
        >
          <Input
            type="date"
            name="expires_on"
            defaultValue={dayOf(initial?.expires_at ?? null)}
          />
        </Labeled>
      </div>
      {classification === "confidential" ? (
        <fieldset>
          <legend className="mb-2 text-[15px] font-medium">
            Departamentos que podem ler
          </legend>
          <div className="grid gap-x-6 sm:grid-cols-2">
            {departments.map(({ code, name }) => (
              <label
                key={code}
                className="flex min-h-10 items-center gap-3 text-[15px]"
              >
                <input
                  type="checkbox"
                  name="departments"
                  value={code}
                  defaultChecked={initial?.departments.includes(code)}
                  className="size-4 accent-accent"
                />
                {name}
              </label>
            ))}
          </div>
        </fieldset>
      ) : null}
    </>
  );
}
