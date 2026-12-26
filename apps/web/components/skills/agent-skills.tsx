"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api, type AgentWorkspace } from "@/services/api";

type Skill = NonNullable<AgentWorkspace["capabilities"]>["skills"][number];

export function AgentSkills({
  code,
  skills,
  canManage,
}: {
  code: string;
  skills: Skill[];
  canManage: boolean;
}) {
  return (
    <section className="mt-12">
      <h2 className="text-xl font-semibold tracking-tight">Skills</h2>
      <p className="mt-2 max-w-[65ch] leading-relaxed text-muted">
        Cálculos e conferências feitos por código, não pela IA.
        {canManage
          ? " Uma skill desligada deixa de ser oferecida a partir da próxima tarefa."
          : null}
      </p>
      <ul className="mt-5 divide-y divide-line card">
        {skills.map((skill) => (
          <SkillRow
            key={skill.code}
            code={code}
            skill={skill}
            canManage={canManage}
          />
        ))}
      </ul>
    </section>
  );
}

function SkillRow({
  code,
  skill,
  canManage,
}: {
  code: string;
  skill: Skill;
  canManage: boolean;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function change() {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.setAgentSkill(code, skill.code, !skill.enabled);
      router.refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "A ação falhou.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 px-5 py-4 sm:flex-nowrap">
      <div>
        <Link
          href={`/skills/${skill.code}`}
          className="font-semibold underline-offset-4 hover:underline"
        >
          {skill.name}
        </Link>
        {skill.enabled ? null : (
          <span className="ml-3 text-sm text-warning">Desligada</span>
        )}
        <p className="mt-0.5 text-[15px] text-muted">{skill.description}</p>
        {error ? (
          <p role="alert" className="mt-2 text-danger">
            {error}
          </p>
        ) : null}
      </div>
      {canManage ? (
        <Button
          className="shrink-0"
          onClick={change}
          aria-disabled={busy}
          aria-label={`${skill.enabled ? "Desligar" : "Ligar"} ${skill.name}`}
        >
          {skill.enabled ? "Desligar" : "Ligar"}
        </Button>
      ) : null}
    </li>
  );
}
