"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import {
  DocumentFieldset,
  readFields,
} from "@/components/knowledge/document-fields";
import { PassageText, place } from "@/components/knowledge/passage";
import { Button } from "@/components/ui/button";
import { ConfirmButton } from "@/components/ui/confirm";
import { PageHeader } from "@/components/ui/page-header";
import { useAction } from "@/hooks/use-action";
import { classificationNames, count, dateTime } from "@/lib/format";
import { api, type Department, type DocumentDetail } from "@/services/api";

export function DocumentView({
  document,
  departments,
  canManage,
}: {
  document: DocumentDetail;
  departments: Department[];
  canManage: boolean;
}) {
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const { busy, error, run } = useAction(() => {
    setEditing(false);
    router.refresh();
  });
  const names = document.departments.map(
    (code) => departments.find((item) => item.code === code)?.name ?? code,
  );
  const facts = [
    ["Origem", document.source],
    [
      "Classificação",
      `${classificationNames[document.classification]}${names.length ? `: ${names.join(", ")}` : ""}`,
    ],
    [
      "Enviado",
      `${dateTime.format(new Date(document.created_at))}, por ${document.uploaded_by}`,
    ],
    [
      "Válido até",
      document.expires_at
        ? dateTime.format(new Date(document.expires_at))
        : "Sem prazo",
    ],
    ["Arquivo enviado", document.file_name],
    [
      "Dados sensíveis trocados",
      document.masked ? String(document.masked) : "Nenhum encontrado",
    ],
  ];
  return (
    <div className="max-w-4xl">
      <PageHeader
        title={document.title}
        back={{ href: "/knowledge", label: "Documentos" }}
      />
      <div className="grid grid-cols-1 gap-10">
        <dl className="grid gap-x-8 gap-y-5 card px-6 py-5 sm:grid-cols-2">
          {facts.map(([term, value]) => (
            <div key={term} className="min-w-0">
              <dt className="text-sm text-muted">{term}</dt>
              <dd className="mt-1 break-words">{value}</dd>
            </div>
          ))}
        </dl>
        {canManage && !editing ? (
          <div className="flex flex-wrap gap-3">
            <Button onClick={() => setEditing(true)}>Editar</Button>
            <ConfirmButton
              label="Apagar documento"
              confirmLabel="Apagar agora"
              warning="O texto é apagado e não pode ser recuperado. Tarefas antigas que o consultaram continuam mostrando os trechos que usaram."
              action={() => api.deleteDocument(document.id)}
              onDone={() => router.push("/knowledge")}
            />
          </div>
        ) : null}
        {editing ? (
          <form
            className="grid grid-cols-1 gap-5"
            onSubmit={(event) => {
              event.preventDefault();
              const fields = readFields(event.currentTarget);
              void run(() => api.updateDocument(document.id, fields));
            }}
          >
            <DocumentFieldset initial={document} departments={departments} />
            {error ? (
              <p role="alert" className="text-danger">
                {error}
              </p>
            ) : null}
            <div className="flex flex-wrap gap-3">
              <Button type="submit" variant="primary" aria-disabled={busy}>
                Salvar
              </Button>
              <Button variant="ghost" onClick={() => setEditing(false)}>
                Voltar
              </Button>
            </div>
          </form>
        ) : null}
        <section>
          <h2 className="text-xl font-semibold tracking-tight">
            {count(document.passages.length, "trecho", "trechos")}
          </h2>
          <p className="mt-1 mb-4 max-w-[70ch] leading-relaxed text-muted">
            É assim que os agentes leem o documento. O fim de um trecho pode se
            repetir no começo do seguinte.
          </p>
          <ol className="divide-y divide-line card">
            {document.passages.map((passage) => (
              <li
                key={passage.position}
                id={`trecho-${passage.position}`}
                className="scroll-mt-16 px-5 py-4 target:bg-fill"
              >
                <h3 className="mb-1.5 text-sm text-muted">{place(passage)}</h3>
                <PassageText>{passage.content}</PassageText>
              </li>
            ))}
          </ol>
        </section>
      </div>
    </div>
  );
}
