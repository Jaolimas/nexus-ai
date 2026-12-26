from decimal import Decimal
from typing import Annotated, Literal

from backend.skills.contracts import (
    Number,
    SkillContext,
    SkillError,
    SkillModel,
    SkillOutput,
    Text,
    percent,
    size,
)

Kind = Literal["fact", "inference", "hypothesis"]
_LABELS: dict[Kind, str] = {"fact": "Fato", "inference": "Inferência", "hypothesis": "Hipótese"}


class Statement(SkillModel):
    text: Text
    kind: Kind
    # Obrigatórias para fatos. Uma hipótese pode vir sem fonte.
    sources: Annotated[list[Text], size(0, 20)]


class Section(SkillModel):
    heading: Text
    statements: Annotated[list[Statement], size(1, 30)]


class Input(SkillModel):
    title: Text
    summary: Annotated[str, size(1, 3000)]
    sections: Annotated[list[Section], size(1, 15)]
    recommendations: Annotated[list[Text], size(0, 15)]
    limitations: Annotated[list[Text], size(0, 15)]


class Output(SkillOutput):
    markdown: str
    facts: int
    inferences: int
    hypotheses: int
    statements_with_source_percent: Number | None
    sources_used: list[str]


def run(data: Input, context: SkillContext) -> Output:
    statements = [item for section in data.sections for item in section.statements]
    for item in statements:
        if item.kind == "fact" and not item.sources:
            raise SkillError("invalid_input", f"Fato sem fonte: {item.text[:100]}")
        for source in item.sources:
            context.text(source)
    kinds = [item.kind for item in statements]
    sourced = sum(bool(item.sources) for item in statements)
    notes = ["O relatório reúne o que foi informado; confira os fatos com a skill fact_checking."]
    if not data.limitations:
        notes.append("Nenhuma limitação foi informada. Confirme que não há.")
    return Output(
        markdown=_write(data),
        facts=kinds.count("fact"),
        inferences=kinds.count("inference"),
        hypotheses=kinds.count("hypothesis"),
        statements_with_source_percent=percent(Decimal(sourced), Decimal(len(statements))),
        sources_used=sorted({source for item in statements for source in item.sources}),
        notes=notes,
    )


def _write(data: Input) -> str:
    blocks = [f"# {_line(data.title)}", data.summary.strip()]
    for section in data.sections:
        lines = [f"## {_line(section.heading)}", ""]
        for item in section.statements:
            origin = f" (fonte: {', '.join(item.sources)})" if item.sources else " (sem fonte)"
            lines.append(f"- **{_LABELS[item.kind]}:** {_line(item.text)}{origin}")
        blocks.append("\n".join(lines))
    for heading, items in (
        ("Recomendações", data.recommendations),
        ("Limitações", data.limitations),
    ):
        if items:
            blocks.append("\n".join([f"## {heading}", "", *(f"- {_line(item)}" for item in items)]))
    return "\n\n".join(blocks) + "\n"


def _line(text: str) -> str:
    """Uma quebra de linha no meio do item criaria títulos e listas que ninguém escreveu."""
    return " ".join(text.split())
