from decimal import Decimal
from typing import Annotated

from backend.skills.contracts import (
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
from backend.skills.library.forecast import forecast


class Scenario(SkillModel):
    name: Text
    growth_percent: Number


class Input(SkillModel):
    sources: Sources
    currency: Text
    # Do mais antigo para o mais recente, em períodos de mesma duração.
    history: Annotated[list[Number], size(4, 120)]
    periods_ahead: Annotated[int, between(1, 24)]
    # Crescimento por período que alguém supôs. Vazio quando não há premissa.
    scenarios: Annotated[list[Scenario], size(0, 5)]


class Point(SkillModel):
    period: int
    value: Number
    low: Number
    high: Number


class ScenarioResult(SkillModel):
    name: str
    growth_percent: Number
    values: list[Number]
    total: Number


class Output(SkillOutput):
    currency: str
    method: str
    average_error: Number
    tested_periods: int
    projection: list[Point]
    total: Number
    scenarios: list[ScenarioResult]


def run(data: Input, _: SkillContext) -> Output:
    if any(scenario.growth_percent <= -100 for scenario in data.scenarios):
        raise SkillError("invalid_input", "Um cenário não pode cair 100% ou mais por período.")
    if any(scenario.growth_percent > 1000 for scenario in data.scenarios):
        raise SkillError("invalid_input", "Um cenário não pode crescer mais de 1000% por período.")
    result = forecast(data.history, data.periods_ahead)
    notes = [
        f"Projeção pelo método que menos errou em {result.tested} períodos do próprio histórico. "
        "Supõe que o futuro repita o passado.",
        "A faixa usa o erro médio passado. Ela não garante limites e tende a ser estreita para "
        "períodos distantes.",
    ]
    if len(data.history) < 12:
        notes.append("Com menos de 12 períodos não dá para ver sazonalidade.")
    if data.scenarios:
        notes.append("Os cenários aplicam crescimento suposto, não previsto pelos dados.")
    return Output(
        currency=data.currency,
        method=result.method,
        average_error=rounded(result.error),
        tested_periods=result.tested,
        projection=[
            Point(
                period=step,
                value=rounded(value),
                low=rounded(value - result.error),
                high=rounded(value + result.error),
            )
            for step, value in enumerate(result.values, start=1)
        ],
        total=rounded(sum(result.values, Decimal(0))),
        scenarios=[
            _grow(data.history[-1], scenario, data.periods_ahead) for scenario in data.scenarios
        ],
        notes=notes,
    )


def _grow(last: Decimal, scenario: Scenario, ahead: int) -> ScenarioResult:
    factor = 1 + scenario.growth_percent / 100
    values = [last * factor**step for step in range(1, ahead + 1)]
    return ScenarioResult(
        name=scenario.name,
        growth_percent=scenario.growth_percent,
        values=[rounded(value) for value in values],
        total=rounded(sum(values, Decimal(0))),
    )
