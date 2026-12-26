import { cn } from "@/lib/utils";
import type { Passage } from "@/services/api";

/** Onde o trecho está no documento. */
export const place = ({ page, section, position }: Passage) =>
  [page ? `Página ${page}` : null, section].filter(Boolean).join(", ") ||
  `Trecho ${position}`;

export function PassageText({
  children,
  clamp = false,
}: {
  children: string;
  clamp?: boolean;
}) {
  return (
    <p
      className={cn(
        "max-w-[75ch] leading-relaxed break-words whitespace-pre-wrap",
        clamp && "line-clamp-5",
      )}
    >
      {children}
    </p>
  );
}
