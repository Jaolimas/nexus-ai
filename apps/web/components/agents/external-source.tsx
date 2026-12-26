import { dateTime } from "@/lib/format";

type Source = {
  name: string;
  url: string;
  fetched_at: string;
  stale: boolean;
};

/** Reconhece a resposta de uma fonte externa, que traz a origem junto com o dado. */
export function externalSource(result: unknown): Source | null {
  if (typeof result !== "object" || result === null || !("source" in result))
    return null;
  const source = result.source as Partial<Source> | null;
  return typeof source === "object" &&
    typeof source?.name === "string" &&
    typeof source.fetched_at === "string" &&
    typeof source.url === "string" &&
    source.url.startsWith("https://")
    ? (source as Source)
    : null;
}

export function ExternalSource({ source }: { source: Source }) {
  return (
    <p className="mt-3 text-[15px]">
      Fonte:{" "}
      <a
        href={source.url}
        target="_blank"
        rel="noreferrer"
        className="text-accent underline-offset-4 hover:underline"
      >
        {source.name}
      </a>
      , coletado em {dateTime.format(new Date(source.fetched_at))}
      {source.stale ? (
        <span className="block text-warning">
          A fonte não respondeu. Este é o último dado guardado.
        </span>
      ) : null}
    </p>
  );
}
