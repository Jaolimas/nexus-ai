from decimal import Decimal
from typing import Annotated, Literal

from backend.skills.contracts import (
    Amount,
    Number,
    SkillContext,
    SkillError,
    SkillModel,
    SkillOutput,
    Sources,
    Text,
    between,
    rounded,
    size,
)
from backend.skills.library.text import comparable

Intent = Literal["informational", "commercial", "transactional", "navigational"]


class Keyword(SkillModel):
    term: Text
    intent: Intent
    # O quanto o termo combina com o que a empresa oferece.
    relevance: Annotated[int, between(0, 10)]
    monthly_searches: Amount | None
    difficulty: Amount | None


class Input(SkillModel):
    sources: Sources
    keywords: Annotated[list[Keyword], size(1, 100)]


class KeywordResult(SkillModel):
    term: str
    intent: Intent
    position: int
    priority: Number
    long_tail: bool
    monthly_searches: Number | None
    difficulty: Number | None


class Group(SkillModel):
    intent: Intent
    terms: list[str]


class Output(SkillOutput):
    keywords: list[KeywordResult]
    groups: list[Group]
    duplicates: list[str]
    without_volume: int


def run(data: Input, _: SkillContext) -> Output:
    unique: dict[str, Keyword] = {}
    duplicates = []
    for item in data.keywords:
        if item.difficulty is not None and item.difficulty > 100:
            raise SkillError("invalid_input", f"{item.term}: a dificuldade vai de 0 a 100.")
        key = comparable(item.term)
        if key in unique:
            duplicates.append(item.term)
        else:
            unique[key] = item
    ranked = sorted(
        unique.values(), key=lambda item: (-_priority(item), -(item.monthly_searches or 0))
    )
    order: tuple[Intent, ...] = ("transactional", "commercial", "informational", "navigational")
    without = sum(item.monthly_searches is None for item in ranked)
    notes = ["Prioridade é relevância vezes 10, menos metade da dificuldade quando conhecida."]
    if without:
        notes.append("Há termos sem volume de busca: a ordem não diz quantas pessoas procuram.")
    return Output(
        keywords=[
            KeywordResult(
                term=item.term,
                intent=item.intent,
                position=position,
                priority=_priority(item),
                long_tail=len(item.term.split()) >= 4,
                monthly_searches=item.monthly_searches,
                difficulty=item.difficulty,
            )
            for position, item in enumerate(ranked, start=1)
        ],
        groups=[
            Group(intent=intent, terms=terms)
            for intent in order
            if (terms := [item.term for item in ranked if item.intent == intent])
        ],
        duplicates=duplicates,
        without_volume=without,
        notes=notes,
    )


def _priority(item: Keyword) -> Decimal:
    return max(rounded(item.relevance * 10 - (item.difficulty or Decimal(0)) / 2, 1), Decimal(0))
