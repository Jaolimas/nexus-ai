"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import {
  DocumentFieldset,
  readFields,
} from "@/components/knowledge/document-fields";
import { PassageText, place } from "@/components/knowledge/passage";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import {
  Message,
  Notice,
  PermissionDenied,
  StaleAlert,
} from "@/components/ui/message";
import { Skeleton } from "@/components/ui/skeleton";
import { useAction } from "@/hooks/use-action";
import { usePolling } from "@/hooks/use-polling";
import { classificationNames, count, dateTime } from "@/lib/format";
import {
  api,
  type Department,
  type Library,
  type SearchHit,
} from "@/services/api";

const heading = "mb-4 text-xl font-semibold tracking-tight";
const MAX_MB = 8;

export function KnowledgeBase({ departments }: { departments: Department[] }) {
  const [version, setVersion] = useState(0);
  const refresh = useCallback(() => setVersion((value) => value + 1), []);
  const [indexing, setIndexing] = useState(false);
  const read = useCallback(
    async (signal: AbortSignal) => {
      const library = await api.documents(signal);
      setIndexing(library.model.available && library.model.pending > 0);
      return library;
    },
    // Um envio pede uma leitura nova.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [version],
  );
  const { data, error, denied } = usePolling(read, indexing ? 2000 : 30_000);
  if (denied) return <PermissionDenied />;
  if (!data)
    return error ? (
      <Message title="Não foi possível ler os documentos">{error}</Message>
    ) : (
      <Skeleton className="h-96" />
    );
  return (
    <div className="grid grid-cols-1 gap-10">
      {error ? <StaleAlert error={error} readAt={null} /> : null}
      {data.model.available ? null : (
        <Notice>
          A busca está usando só as palavras do texto. Para buscar também pelo
          significado, rode uma vez <code>npm run download-search-model</code>{" "}
          (130 MB, gratuito, funciona sem internet depois).
        </Notice>
      )}
      {data.documents.length > 0 ? <Search /> : null}
      {data.can_manage ? (
        <Upload
          departments={departments}
          startOpen={data.documents.length === 0}
          onDone={refresh}
        />
      ) : null}
      <Documents library={data} departments={departments} />
    </div>
  );
}

function Search() {
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const { busy, error, run } = useAction(() => undefined);
  return (
    <section>
      <h2 className={heading}>Pesquisar</h2>
      <form
        role="search"
        className="flex flex-wrap gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          const query = String(
            new FormData(event.currentTarget).get("query") ?? "",
          ).trim();
          if (query.length < 2) return;
          void run(async () => setHits(await api.searchDocuments(query)));
        }}
      >
        <Input
          type="search"
          name="query"
          aria-label="O que você procura"
          placeholder="Quantos dias de férias cada pessoa tem?"
          maxLength={300}
          className="min-w-0 flex-1 basis-60"
        />
        <Button type="submit" aria-disabled={busy} className="h-11">
          Pesquisar
        </Button>
      </form>
      {error ? (
        <p role="alert" className="mt-3 text-danger">
          {error}
        </p>
      ) : null}
      {hits ? (
        <div role="status" className="mt-5">
          {hits.length === 0 ? (
            <p className="text-muted">Nenhum trecho encontrado.</p>
          ) : (
            <>
              <p className="mb-3 text-sm text-muted">
                Os trechos mais próximos, do mais para o menos parecido. Eles
                podem não responder à pergunta.
              </p>
              <ol className="divide-y divide-line card">
                {hits.map((hit) => (
                  <li
                    key={`${hit.document_id}-${hit.passage.position}`}
                    className="px-5 py-4"
                  >
                    <Link
                      href={`/knowledge/${hit.document_id}#trecho-${hit.passage.position}`}
                      className="font-medium text-accent underline-offset-4 hover:underline"
                    >
                      {hit.title}
                    </Link>
                    <p className="mt-0.5 mb-2 text-sm text-muted">
                      {place(hit.passage)}
                    </p>
                    <PassageText clamp>{hit.passage.content}</PassageText>
                  </li>
                ))}
              </ol>
            </>
          )}
        </div>
      ) : null}
    </section>
  );
}

function Upload({
  departments,
  startOpen,
  onDone,
}: {
  departments: Department[];
  startOpen: boolean;
  onDone: () => void;
}) {
  const [open, setOpen] = useState(startOpen);
  const [done, setDone] = useState<string | null>(null);
  const { busy, error, setError, run } = useAction(onDone);

  function send(form: HTMLFormElement) {
    const input = form.elements.namedItem("file") as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return setError("Escolha um arquivo.");
    if (file.size > MAX_MB * 1024 * 1024)
      return setError(`O arquivo passa de ${MAX_MB} MB.`);
    const fields = readFields(form);
    if (!fields.title || !fields.source)
      return setError("Preencha o título e a origem.");
    const body = new FormData();
    body.set("file", file);
    body.set("title", fields.title);
    body.set("source", fields.source);
    body.set("classification", fields.classification);
    for (const code of fields.departments) body.append("departments", code);
    if (fields.expires_at) body.set("expires_at", fields.expires_at);
    void run(async () => {
      const { masked } = await api.addDocument(body);
      setDone(
        masked > 0
          ? `Documento enviado. ${count(masked, "dado sensível foi trocado", "dados sensíveis foram trocados")} por um marcador.`
          : "Documento enviado.",
      );
      setOpen(false);
    });
  }

  return (
    <section>
      {done ? (
        <p role="status" className="mb-4 text-success">
          {done}
        </p>
      ) : null}
      {open ? (
        <form
          noValidate
          className="grid grid-cols-1 gap-5 card px-6 py-5"
          onSubmit={(event) => {
            event.preventDefault();
            send(event.currentTarget);
          }}
        >
          <h2 className="text-xl font-semibold tracking-tight">
            Enviar documento
          </h2>
          <label className="grid gap-1.5 text-[15px] font-medium">
            Arquivo
            <input
              type="file"
              name="file"
              accept=".pdf,.docx,.md,.txt,.csv"
              className="w-full text-[15px] font-normal text-muted file:mr-4 file:min-h-10 file:cursor-pointer file:rounded-full file:border file:border-solid file:border-control file:bg-transparent file:px-4 file:font-medium file:text-ink"
            />
            <span className="text-sm leading-relaxed font-normal text-muted">
              PDF, DOCX, MD, TXT ou CSV, até {MAX_MB} MB. Só o texto é guardado,
              sem senhas, chaves, CPFs nem cartões.
            </span>
          </label>
          <DocumentFieldset departments={departments} />
          {error ? (
            <p role="alert" className="text-danger">
              {error}
            </p>
          ) : null}
          <div className="flex flex-wrap gap-3">
            <Button type="submit" variant="primary" aria-disabled={busy}>
              {busy ? "Enviando" : "Enviar documento"}
            </Button>
            {startOpen ? null : (
              <Button variant="ghost" onClick={() => setOpen(false)}>
                Voltar
              </Button>
            )}
          </div>
        </form>
      ) : (
        <Button
          variant="primary"
          onClick={() => {
            setDone(null);
            setOpen(true);
          }}
        >
          Enviar documento
        </Button>
      )}
    </section>
  );
}

function Documents({
  library,
  departments,
}: {
  library: Library;
  departments: Department[];
}) {
  const names = new Map(departments.map(({ code, name }) => [code, name]));
  if (library.documents.length === 0)
    return (
      <Message title="Nenhum documento ainda">
        {library.can_manage
          ? "Comece por uma política, um contrato ou um plano que os agentes precisem conhecer."
          : "Os documentos aparecem aqui quando alguém com permissão os enviar."}
      </Message>
    );
  return (
    <section>
      <h2 className={heading}>
        {count(library.documents.length, "documento", "documentos")}
      </h2>
      <ul className="divide-y divide-line card">
        {library.documents.map((item) => {
          const expired =
            item.expires_at && new Date(item.expires_at) < new Date();
          return (
            <li key={item.id} className="px-5 py-4">
              <Link
                href={`/knowledge/${item.id}`}
                className="font-medium break-words text-accent underline-offset-4 hover:underline"
              >
                {item.title}
              </Link>
              <p className="mt-1 text-[15px]">
                {classificationNames[item.classification]}
                {item.departments.length > 0
                  ? `: ${item.departments.map((code) => names.get(code) ?? code).join(", ")}`
                  : null}
                {expired ? (
                  <span className="ml-3 text-warning">Vencido</span>
                ) : null}
              </p>
              <p className="mt-1 text-sm text-muted">
                {item.source}. Enviado por {item.uploaded_by} em{" "}
                {dateTime.format(new Date(item.created_at))}.
                {library.model.available && item.indexed < item.chunks
                  ? ` Preparando a busca: ${item.indexed} de ${item.chunks} trechos.`
                  : null}
              </p>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
