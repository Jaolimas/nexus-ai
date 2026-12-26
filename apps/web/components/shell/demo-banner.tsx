/** Presente em todas as telas da demonstração, para nenhum número passar por real. */
export function DemoBanner() {
  return (
    <p className="glass sticky top-3 z-20 mx-auto mt-4 w-fit rounded-full px-5 py-2.5 text-[15px] leading-snug lg:mt-3">
      <strong className="font-semibold text-warning">
        Demonstração com dados fictícios.
      </strong>{" "}
      <span className="max-md:sr-only">
        Nenhum número aqui é de uma empresa real, e nada pode ser alterado.
      </span>
    </p>
  );
}
