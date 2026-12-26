import { Skeleton } from "@/components/ui/skeleton";

export default function WorkspaceLoading() {
  return (
    <div role="status" aria-label="Carregando" className="grid gap-6">
      <Skeleton className="h-9 w-56" />
      <Skeleton className="h-96" />
    </div>
  );
}
