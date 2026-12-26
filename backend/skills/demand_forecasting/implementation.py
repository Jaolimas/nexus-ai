from decimal import Decimal
from typing import Annotated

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
from backend.skills.library.forecast import forecast


class Input(SkillModel):
    sources: Sources
    item: Text
    # Unidades por período, do mais antigo para o mais recente.
    history: Annotated[list[Amount], size(4, 120)]
    # Períodos em um ciclo: 12 para meses em um ano, 7 para dias em uma semana. Nulo sem ciclo.
    season_length: int | None
    periods_ahead: Annotated[int, between(1, 24)]


class Point(SkillModel):
    period: int
    units: Number
    low: Number
    high: Number


class MethodError(SkillModel):
    method: str
    average_error: Number


class Output(SkillOutput):
    item: str
    method: str
    compared: list[MethodError]
    average_demand: Number
    periods_without_demand: int
    projection: list[Point]
    total_units: Number


def run(data: Input, _: SkillContext) -> Output:
    season = data.season_length
    if season is not None and not 2 <= season <= 52:
        raise SkillError("invalid_input", "O ciclo deve ter de 2 a 52 períodos.")
    notes = ["Supõe que preço, divulgação e concorrência continuem como no histórico."]
    if season and len(data.history) < season * 2:
        notes.append(f"O ciclo de {season} períodos foi ignorado: são precisos dois ciclos.")
        season = None
    empty = sum(value == 0 for value in data.history)
    if empty * 2 >= len(data.history):
        notes.append("A demanda é esporádica: a média por período engana.")
    elif empty:
        notes.append("Zeros podem ser falta de estoque, e não falta de procura. Confira.")
    result = forecast(data.history, data.periods_ahead, season)
    # Uma tendência de queda não pode virar demanda negativa.
    values = [max(value, Decimal(0)) for value in result.values]
    return Output(
        item=data.item,
        method=result.method,
        compared=[
            MethodError(method=name, average_error=rounded(error))
            for name, error in sorted(result.errors.items(), key=lambda item: item[1])
        ],
        average_demand=rounded(sum(data.history, Decimal(0)) / len(data.history)),
        periods_without_demand=empty,
        projection=[
            Point(
                period=step,
                units=rounded(value, 1),
                low=rounded(max(value - result.error, Decimal(0)), 1),
                high=rounded(value + result.error, 1),
            )
            for step, value in enumerate(values, start=1)
        ],
        total_units=rounded(sum(values, Decimal(0)), 1),
        notes=notes,
    )
