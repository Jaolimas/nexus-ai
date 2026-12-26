from decimal import Decimal
from typing import Annotated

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


class Part(SkillModel):
    name: Text
    percent: Amount


class Period(SkillModel):
    period: Text
    value: Positive


class Input(SkillModel):
    sources: Sources
    currency: Text
    unit: Text
    universe: Positive
    # Recortes aplicados em sequência, cada um sobre o que restou do anterior.
    filters: Annotated[list[Part], size(0, 10)]
    yearly_spend: Amount | None
    shares: Annotated[list[Part], size(0, 50)]
    history: Annotated[list[Period], size(0, 40)]


class Step(SkillModel):
    name: str
    percent: Number
    remaining: Number


class Output(SkillOutput):
    unit: str
    currency: str
    steps: list[Step]
    reachable: Number
    yearly_value: Number | None
    growth_percent: Number | None
    average_growth_percent: Number | None
    leader: str | None
    known_share_percent: Number | None
    # Soma dos quadrados das participações conhecidas, de 0 a 10.000.
    concentration_index: Number | None


def run(data: Input, _: SkillContext) -> Output:
    if any(part.percent > 100 for part in (*data.filters, *data.shares)):
        raise SkillError("invalid_input", "Uma porcentagem não pode passar de 100.")
    known = sum((part.percent for part in data.shares), Decimal(0))
    if known > Decimal("100.5"):
        raise SkillError("invalid_input", "As participações somam mais de 100%.")
    remaining, steps = data.universe, []
    for part in data.filters:
        remaining = remaining * part.percent / 100
        steps.append(Step(name=part.name, percent=part.percent, remaining=rounded(remaining)))
    growth = average = None
    if len(data.history) > 1:
        first, last = data.history[0].value, data.history[-1].value
        growth = percent(last - first, first)
        average = rounded(((last / first) ** (Decimal(1) / (len(data.history) - 1)) - 1) * 100)
    notes = ["É uma estimativa de cima para baixo: ela herda o erro de cada porcentagem usada."]
    if average is not None:
        notes.append("O crescimento médio supõe períodos do mesmo tamanho e em ordem.")
    if data.shares and known < 99:
        notes.append("As participações não somam 100%: a concentração real pode ser maior.")
    return Output(
        unit=data.unit,
        currency=data.currency,
        steps=steps,
        reachable=rounded(remaining),
        yearly_value=None if data.yearly_spend is None else rounded(remaining * data.yearly_spend),
        growth_percent=growth,
        average_growth_percent=average,
        leader=max(data.shares, key=lambda part: part.percent).name if data.shares else None,
        known_share_percent=rounded(known) if data.shares else None,
        concentration_index=rounded(sum((p.percent**2 for p in data.shares), Decimal(0)))
        if data.shares
        else None,
        notes=notes,
    )
