from decimal import Decimal
from typing import Annotated, Literal

from backend.skills.contracts import (
    Amount,
    Number,
    Positive,
    SkillContext,
    SkillError,
    SkillModel,
    SkillOutput,
    Sources,
    Text,
    percent,
    rounded,
    size,
)


class Criterion(SkillModel):
    name: Text
    weight: Positive


class Lead(SkillModel):
    name: Text
    # Uma nota de 0 a 10 por critério, na ordem dos critérios. Nula quando não se sabe.
    scores: list[Amount | None]


class Input(SkillModel):
    sources: Sources
    criteria: Annotated[list[Criterion], size(1, 12)]
    leads: Annotated[list[Lead], size(1, 200)]


class LeadResult(SkillModel):
    name: str
    position: int
    score: Number
    tier: Literal["hot", "warm", "cold", "unknown"]
    # Parte do peso que tem nota. A pontuação só considera o que se sabe.
    known_percent: Number
    strongest: str | None
    weakest: str | None
    missing: list[str]


class Output(SkillOutput):
    leads: list[LeadResult]


def run(data: Input, _: SkillContext) -> Output:
    results = [_score(lead, data.criteria) for lead in data.leads]
    results.sort(key=lambda lead: (lead.tier == "unknown", -lead.score))
    for position, lead in enumerate(results, start=1):
        lead.position = position
    notes = ["A ordem reflete as notas e os pesos dados. Não é uma probabilidade de compra."]
    if any(lead.tier == "unknown" for lead in results):
        notes.append("Leads com menos da metade do peso conhecida não foram classificados.")
    return Output(leads=results, notes=notes)


def _score(lead: Lead, criteria: list[Criterion]) -> LeadResult:
    if len(lead.scores) != len(criteria):
        raise SkillError("invalid_input", f"{lead.name}: envie uma nota, ou nulo, por critério.")
    if any(score is not None and score > 10 for score in lead.scores):
        raise SkillError("invalid_input", f"{lead.name}: as notas vão de 0 a 10.")
    known = [
        (score, criterion)
        for score, criterion in zip(lead.scores, criteria, strict=True)
        if score is not None
    ]
    weight = sum((criterion.weight for _, criterion in known), Decimal(0))
    whole = sum((criterion.weight for criterion in criteria), Decimal(0))
    points = sum((score * criterion.weight for score, criterion in known), Decimal(0))
    score = rounded(points / weight * 10, 1) if weight else Decimal(0)
    ordered = sorted(known, key=lambda item: item[0])
    return LeadResult(
        name=lead.name,
        position=0,
        score=score,
        tier="unknown"
        if weight * 2 < whole
        else "hot"
        if score >= 70
        else "warm"
        if score >= 40
        else "cold",
        known_percent=percent(weight, whole) or Decimal(0),
        strongest=ordered[-1][1].name if ordered else None,
        weakest=ordered[0][1].name if ordered else None,
        missing=[
            criterion.name
            for score, criterion in zip(lead.scores, criteria, strict=True)
            if score is None
        ],
    )
