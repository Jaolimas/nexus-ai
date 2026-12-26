import { cn } from "@/lib/utils";

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "rounded-[1.25rem] bg-panel motion-safe:animate-pulse",
        className,
      )}
    />
  );
}
