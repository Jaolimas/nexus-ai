from decimal import ROUND_CEILING, Decimal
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
    size,
)


class Stage(SkillModel):
    name: Text
    count: Amount


class Input(SkillModel):
    sources: Sources
    currency: Text
    # Do topo do funil até o cliente.
    stages: Annotated[list[Stage], size(2, 8)]
    revenue_target: Positive
    average_ticket: Positive


class Conversion(SkillModel):
    from_stage: str
    to_stage: str
    percent: Number
    lost: Number


class Need(SkillModel):
    stage: str
    needed: int


class Output(SkillOutput):
    currency: str
    conversions: list[Conversion]
    overall_percent: Number
    weakest_step: str
    current_revenue: Number
    customers_needed: int
    needed_by_stage: list[Need]


def run(data: Input, _: SkillContext) -> Output:
    counts = [stage.count for stage in data.stages]
    if counts != sorted(counts, reverse=True):
        raise SkillError("invalid_input", "Uma etapa não pode ter mais gente que a anterior.")
    if counts[-1] == 0:
        raise SkillError(
            "insufficient_data", "Sem nenhum cliente no período, não há conversão para projetar."
        )
    conversions = [
        Conversion(
            from_stage=before.name,
            to_stage=after.name,
            percent=percent(after.count, before.count) or Decimal(0),
            lost=before.count - after.count,
        )
        for before, after in zip(data.stages, data.stages[1:], strict=False)
    ]
    weakest = min(conversions, key=lambda step: step.percent)
    customers = data.revenue_target / data.average_ticket
    notes = [
        "Supõe que as conversões e o valor médio por venda continuem os mesmos do período dado."
    ]
    if counts[-1] < 10:
        notes.append("Há menos de 10 clientes no período: as conversões podem variar muito.")
    return Output(
        currency=data.currency,
        conversions=conversions,
        overall_percent=percent(counts[-1], counts[0]) or Decimal(0),
        weakest_step=f"{weakest.from_stage} para {weakest.to_stage}",
        current_revenue=counts[-1] * data.average_ticket,
        customers_needed=_up(customers),
        needed_by_stage=[
            Need(stage=stage.name, needed=_up(customers * stage.count / counts[-1]))
            for stage in data.stages
        ],
        notes=notes,
    )


def _up(value: Decimal) -> int:
    # Meio cliente não existe. O arredondamento prévio evita que 100,000…1 vire 101.
    return int(value.quantize(Decimal("0.000001")).to_integral_value(ROUND_CEILING))
