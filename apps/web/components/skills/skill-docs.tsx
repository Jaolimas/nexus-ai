/** Mostra o SKILL.md, que só usa títulos, parágrafos e listas simples. */
export function SkillDocs({ markdown }: { markdown: string }) {
  const [, ...sections] = markdown.split(/^## /m);
  return (
    <div className="grid gap-x-10 gap-y-7 md:grid-cols-2">
      {sections.map((section) => {
        const [title, ...rest] = section.trim().split("\n");
        const lines = rest.filter(Boolean);
        const ordered = lines[0]?.startsWith("1. ");
        const items = lines.map((line) => line.replace(/^(-|\d+\.) /, ""));
        const List = ordered ? "ol" : "ul";
        return (
          <section key={title}>
            <h3 className="font-semibold">{title}</h3>
            {ordered || lines[0]?.startsWith("- ") ? (
              <List
                className={`mt-2 grid gap-1.5 pl-5 leading-relaxed text-muted ${ordered ? "list-decimal" : "list-disc"}`}
              >
                {items.map((item) => (
                  <li key={item}>{inline(item)}</li>
                ))}
              </List>
            ) : (
              <p className="mt-2 leading-relaxed text-muted">
                {inline(items.join(" "))}
              </p>
            )}
          </section>
        );
      })}
    </div>
  );
}

const inline = (text: string) =>
  text.split("`").map((part, index) =>
    index % 2 ? (
      <code key={index} className="text-ink">
        {part}
      </code>
    ) : (
      part
    ),
  );
