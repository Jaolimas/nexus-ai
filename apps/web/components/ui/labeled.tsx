import type { ReactNode } from "react";

/** Um campo com o nome sempre visível e, se preciso, uma explicação curta. */
export function Labeled({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="grid content-start gap-1.5 text-[15px] font-medium">
      {label}
      {children}
      {hint ? (
        <span className="text-sm leading-relaxed font-normal text-muted">
          {hint}
        </span>
      ) : null}
    </label>
  );
}
