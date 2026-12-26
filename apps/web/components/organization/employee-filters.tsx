"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useTransition } from "react";
import { Input, Select } from "@/components/ui/field";
import { statusNames } from "@/lib/format";

type Props = {
  departments: { code: string; name: string }[];
  values: { q: string; department: string; status: string };
};

/** Os filtros vivem na URL: dá para voltar, recarregar e compartilhar a busca. */
export function EmployeeFilters({ departments, values }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const formRef = useRef<HTMLFormElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const [pending, startTransition] = useTransition();

  useEffect(() => () => clearTimeout(timer.current), []);

  function apply(delay = 0) {
    clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      if (!formRef.current) return;
      const query = new URLSearchParams();
      for (const [name, value] of new FormData(formRef.current)) {
        if (typeof value === "string" && value.trim())
          query.set(name, value.trim());
      }
      const search = query.toString();
      startTransition(() => {
        router.replace(search ? `${pathname}?${search}` : pathname, {
          scroll: false,
        });
      });
    }, delay);
  }

  return (
    <form
      ref={formRef}
      role="search"
      aria-busy={pending}
      onSubmit={(event) => {
        event.preventDefault();
        apply();
      }}
      className="mb-6 grid gap-4 sm:grid-cols-[minmax(0,1fr)_12rem_10rem]"
    >
      <label className="grid gap-1.5 text-[15px] font-medium">
        Buscar
        <Input
          type="search"
          name="q"
          maxLength={100}
          placeholder="Nome, código ou missão"
          defaultValue={values.q}
          onChange={() => apply(250)}
        />
      </label>
      <label className="grid gap-1.5 text-[15px] font-medium">
        Departamento
        <Select
          name="department"
          defaultValue={values.department}
          onChange={() => apply()}
        >
          <option value="">Todos</option>
          {departments.map(({ code, name }) => (
            <option key={code} value={code}>
              {name}
            </option>
          ))}
        </Select>
      </label>
      <label className="grid gap-1.5 text-[15px] font-medium">
        Situação
        <Select
          name="status"
          defaultValue={values.status}
          onChange={() => apply()}
        >
          <option value="">Todas</option>
          {Object.entries(statusNames).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
      </label>
    </form>
  );
}
