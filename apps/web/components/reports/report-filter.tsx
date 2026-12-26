"use client";

import { useRouter } from "next/navigation";
import { Select } from "@/components/ui/field";

export function ReportFilter({
  value,
  options,
}: {
  value: string;
  options: { code: string; name: string }[];
}) {
  const router = useRouter();
  return (
    <div className="mb-6 max-w-xs">
      <label htmlFor="workflow" className="mb-1.5 block font-medium">
        Workflow
      </label>
      <Select
        id="workflow"
        value={value}
        onChange={({ target }) =>
          router.push(
            target.value
              ? `/reports?workflow=${encodeURIComponent(target.value)}`
              : "/reports",
          )
        }
      >
        <option value="">Todos os relatórios</option>
        {options.map(({ code, name }) => (
          <option key={code} value={code}>
            {name}
          </option>
        ))}
      </Select>
    </div>
  );
}
