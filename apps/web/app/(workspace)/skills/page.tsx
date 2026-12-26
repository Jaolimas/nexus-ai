import type { Metadata } from "next";
import Link from "next/link";
import { PermissionDenied } from "@/components/ui/message";
import { PageHeader } from "@/components/ui/page-header";
import { count, skillCategoryNames } from "@/lib/format";
import type { SkillCategory, SkillSummary } from "@/services/api";
import { load } from "@/services/server-api";

export const metadata: Metadata = { title: "Skills" };

export default async function SkillsPage() {
  const skills = await load<SkillSummary[]>("/skills");
  if (!skills) return <PermissionDenied />;
  const categories = Object.keys(skillCategoryNames) as SkillCategory[];
  return (
    <>
      <PageHeader title="Skills">
        {count(skills.length, "capacidade", "capacidades")} que os agentes usam
        para calcular e conferir com código, em vez de estimar.
      </PageHeader>
      <div className="grid gap-10">
        {categories.map((category) => {
          const items = skills.filter((skill) => skill.category === category);
          if (items.length === 0) return null;
          return (
            <section key={category}>
              <h2 className="mb-3 text-xl font-semibold tracking-tight">
                {skillCategoryNames[category]}
              </h2>
              <ul className="divide-y divide-line card">
                {items.map((skill) => (
                  <SkillRow key={skill.code} skill={skill} />
                ))}
              </ul>
            </section>
          );
        })}
      </div>
    </>
  );
}

function SkillRow({ skill }: { skill: SkillSummary }) {
  return (
    <li className="relative grid gap-x-8 gap-y-2 px-5 py-4 transition-colors hover:bg-fill sm:px-6 md:grid-cols-[minmax(0,1fr)_10rem_8rem]">
      <div>
        <Link
          href={`/skills/${skill.code}`}
          className="font-semibold tracking-tight after:absolute after:inset-0"
        >
          {skill.name}
        </Link>
        <p className="mt-0.5 text-[15px] text-muted">{skill.description}</p>
      </div>
      <p className="text-[15px]">
        <span className="text-muted md:block">Quem usa </span>
        {skill.agents.length > 0
          ? skill.agents.map((agent) => agent.name).join(", ")
          : "Nenhum agente pronto ainda"}
      </p>
      <p className="text-[15px]">
        <span className="text-muted md:block">Uso em tarefas </span>
        {skill.uses === 0 ? "Nenhum" : count(skill.uses, "vez", "vezes")}
      </p>
    </li>
  );
}
