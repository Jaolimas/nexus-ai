import { publicRoster } from "@/lib/organization";

export function PublicRoster() {
  const total = publicRoster.reduce((sum, { seats }) => sum + seats, 0);
  return (
    <figure>
      <ul className="grid gap-3.5">
        {publicRoster.map(({ name, seats }) => (
          <li
            key={name}
            className="grid grid-cols-[8.5rem_1fr] items-center gap-4"
          >
            <span className="text-[15px] text-muted">{name}</span>
            <span
              className="flex gap-2"
              role="img"
              aria-label={`${seats} cargos`}
            >
              {Array.from({ length: seats }, (_, seat) => (
                <span key={seat} className="size-8 rounded-[10px] bg-clay" />
              ))}
            </span>
          </li>
        ))}
      </ul>
      <figcaption className="mt-8 max-w-[46ch] text-[15px] leading-relaxed text-muted">
        {publicRoster.length} departamentos e {total} cargos. Nenhum agente age
        fora da empresa sem a sua aprovação.
      </figcaption>
    </figure>
  );
}
