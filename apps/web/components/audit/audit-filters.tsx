"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTransition } from "react";
import { Button, buttonStyles } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { Labeled } from "@/components/ui/labeled";
import { actorNames, entities, eventNames } from "@/lib/audit";

type Values = Record<
  "actor" | "event" | "entity" | "mission" | "from" | "to",
  string
>;

/** Os filtros vivem na URL: dá para voltar, recarregar e compartilhar. */
export function AuditFilters({
  values,
  missions,
}: {
  values: Values;
  missions: { id: string; title: string }[];
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  function apply(form: HTMLFormElement) {
    const query = new URLSearchParams();
    for (const [name, value] of new FormData(form))
      if (typeof value === "string" && value) query.set(name, value);
    startTransition(() => router.push(`/audit?${query}`));
  }

  const events = Object.entries(eventNames).sort((a, b) =>
    a[1].localeCompare(b[1], "pt-BR"),
  );
  return (
    <form
      aria-busy={pending}
      onSubmit={(event) => {
        event.preventDefault();
        apply(event.currentTarget);
      }}
      className="mb-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
    >
      <Labeled label="Quem agiu">
        <Select name="actor" defaultValue={values.actor}>
          <option value="">Todos</option>
          <option value="user">{actorNames.user}s</option>
          <option value="agent">{actorNames.agent}s</option>
          <option value="system">{actorNames.system}</option>
        </Select>
      </Labeled>
      <Labeled label="O que aconteceu">
        <Select name="event" defaultValue={values.event}>
          <option value="">Tudo</option>
          {events.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
      </Labeled>
      <Labeled label="Sobre">
        <Select name="entity" defaultValue={values.entity}>
          <option value="">Qualquer item</option>
          {Object.entries(entities).map(([value, { name }]) => (
            <option key={value} value={value}>
              {name}
            </option>
          ))}
        </Select>
      </Labeled>
      <Labeled label="Missão">
        <Select name="mission" defaultValue={values.mission}>
          <option value="">Todas</option>
          {missions.map(({ id, title }) => (
            <option key={id} value={id}>
              {title}
            </option>
          ))}
        </Select>
      </Labeled>
      <Labeled label="De">
        <Input type="date" name="from" defaultValue={values.from} />
      </Labeled>
      <Labeled label="Até">
        <Input type="date" name="to" defaultValue={values.to} />
      </Labeled>
      <div className="flex flex-wrap gap-3 sm:col-span-2 lg:col-span-3">
        <Button type="submit">Filtrar</Button>
        {Object.values(values).some(Boolean) ? (
          <Link href="/audit" className={buttonStyles("ghost")}>
            Limpar filtros
          </Link>
        ) : null}
      </div>
    </form>
  );
}
