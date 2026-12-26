"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { Notice } from "@/components/ui/message";
import { api, type SkillDetail, type SkillResult } from "@/services/api";

/** Roda a skill com dados de quem está na tela. Não chama a IA. */
export function SkillTrial({
  code,
  example,
}: {
  code: string;
  example: SkillDetail["example"];
}) {
  const [text, setText] = useState(example.texts.pedido);
  const [input, setInput] = useState(() =>
    JSON.stringify(example.arguments, null, 2),
  );
  const [output, setOutput] = useState<SkillResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setError(null);
    setOutput(null);
    let args: unknown;
    try {
      args = JSON.parse(input);
    } catch {
      setError(
        "A entrada não é um JSON válido. Confira vírgulas, aspas e chaves.",
      );
      return;
    }
    setBusy(true);
    try {
      setOutput(await api.trySkill(code, args, text));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "A skill falhou.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2 className="text-xl font-semibold tracking-tight">Experimentar</h2>
      <p className="mt-2 max-w-[65ch] leading-relaxed text-muted">
        Não usa IA nem gasta o seu limite. Os dados abaixo são de demonstração:
        troque pelos seus.
      </p>
      <form onSubmit={submit} noValidate className="mt-5 grid gap-5">
        <div>
          <label htmlFor="trial-text" className="font-semibold">
            Texto de onde vêm os dados
          </label>
          <p id="trial-text-help" className="mt-1 mb-2 text-[15px] text-muted">
            Faz o papel do pedido de uma pessoa. Na entrada, ele é a fonte
            “pedido”.
          </p>
          <Textarea
            id="trial-text"
            rows={4}
            maxLength={20_000}
            value={text}
            onChange={(event) => setText(event.target.value)}
            aria-describedby="trial-text-help"
          />
        </div>
        <div>
          <label htmlFor="trial-input" className="font-semibold">
            Entrada, em JSON
          </label>
          <Textarea
            id="trial-input"
            rows={12}
            spellCheck={false}
            className="mt-2 font-mono text-sm"
            value={input}
            onChange={(event) => setInput(event.target.value)}
            aria-describedby={error ? "trial-error" : undefined}
            aria-invalid={error ? true : undefined}
          />
          {error ? (
            <p id="trial-error" role="alert" className="mt-2 text-danger">
              {error}
            </p>
          ) : null}
        </div>
        <div>
          <Button type="submit" variant="primary" aria-disabled={busy}>
            {busy ? "Executando…" : "Executar skill"}
          </Button>
        </div>
      </form>
      <div role="status">{output ? <Result output={output} /> : null}</div>
    </section>
  );
}

function Result({ output }: { output: SkillResult }) {
  const { notes, ...values } = output.result;
  return (
    <div className="mt-8 grid grid-cols-1 gap-4">
      <h3 className="font-semibold">Resultado</h3>
      {output.unverified ? (
        <Notice>
          Usa números que não estão no texto
          {output.unverified.numbers.length > 0
            ? `: ${output.unverified.numbers
                .map((value) => value.toLocaleString("pt-BR"))
                .join("; ")}`
            : null}
          . Um agente não poderia apresentar este resultado como fato.
        </Notice>
      ) : null}
      <ul className="grid max-w-[75ch] list-disc gap-1.5 pl-5 leading-relaxed text-muted">
        {notes.map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>
      <pre className="max-h-[32rem] overflow-auto card px-5 py-4 text-sm break-words whitespace-pre-wrap">
        {JSON.stringify(values, null, 2)}
      </pre>
    </div>
  );
}
