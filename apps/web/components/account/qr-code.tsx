const QUIET_ZONE = 4;

/** Desenha as linhas de 0 e 1 que a API devolve. Escuro sobre claro, como os leitores esperam. */
export function QrCode({ rows, label }: { rows: string[]; label: string }) {
  const size = rows.length + QUIET_ZONE * 2;
  const path = rows
    .flatMap((row, y) =>
      [...row].map((cell, x) =>
        cell === "1" ? `M${x + QUIET_ZONE} ${y + QUIET_ZONE}h1v1h-1z` : "",
      ),
    )
    .join("");
  return (
    <svg
      viewBox={`0 0 ${size} ${size}`}
      role="img"
      aria-label={label}
      shapeRendering="crispEdges"
      className="size-56 rounded-2xl bg-white"
    >
      <path d={path} fill="#000" />
    </svg>
  );
}
