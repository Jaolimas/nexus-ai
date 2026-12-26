from decimal import ROUND_CEILING, Decimal
from typing import Annotated

from backend.skills.contracts import (
    Amount,
    Number,
    Positive,
    SkillContext,
    SkillModel,
    SkillOutput,
    Sources,
    Text,
    percent,
    rounded,
    size,
)


class Offer(SkillModel):
    supplier: Text
    package_price: Amount
    units_per_package: Positive
    shipping: Amount
    tax_percent: Amount
    delivery_days: Amount | None


class Input(SkillModel):
    sources: Sources
    currency: Text
    units_needed: Positive
    # Prazo máximo aceitável, em dias. Nulo quando não há.
    deadline_days: Amount | None
    offers: Annotated[list[Offer], size(1, 50)]


class OfferResult(SkillModel):
    supplier: str
    position: int
    packages: Number
    total_cost: Number
    cost_per_needed_unit: Number
    leftover_units: Number
    above_cheapest_percent: Number | None
    meets_deadline: bool | None


class Output(SkillOutput):
    currency: str
    offers: list[OfferResult]
    cheapest: str
    cheapest_within_deadline: str | None
    possible_saving: Number


def run(data: Input, _: SkillContext) -> Output:
    priced = sorted(((_price(offer, data), offer) for offer in data.offers), key=lambda x: x[0][1])
    lowest = priced[0][0][1]
    results = [
        OfferResult(
            supplier=offer.supplier,
            position=position,
            packages=packages,
            total_cost=rounded(total),
            cost_per_needed_unit=rounded(total / data.units_needed, 4),
            leftover_units=packages * offer.units_per_package - data.units_needed,
            above_cheapest_percent=percent(total - lowest, lowest),
            meets_deadline=None
            if data.deadline_days is None or offer.delivery_days is None
            else offer.delivery_days <= data.deadline_days,
        )
        for position, ((packages, total), offer) in enumerate(priced, start=1)
    ]
    notes = ["Compara só custo e prazo. Qualidade, garantia e reputação não foram avaliadas."]
    if any(offer.leftover_units for offer in results):
        notes.append("Há ofertas em que sobram unidades porque só se vendem pacotes inteiros.")
    if data.deadline_days is not None and any(item.meets_deadline is None for item in results):
        notes.append("Há ofertas sem prazo de entrega informado.")
    on_time = [item.supplier for item in results if item.meets_deadline]
    return Output(
        currency=data.currency,
        offers=results,
        cheapest=results[0].supplier,
        cheapest_within_deadline=on_time[0] if on_time else None,
        possible_saving=results[-1].total_cost - results[0].total_cost,
        notes=notes,
    )


def _price(offer: Offer, data: Input) -> tuple[Decimal, Decimal]:
    packages = (data.units_needed / offer.units_per_package).to_integral_value(ROUND_CEILING)
    # O imposto incide sobre a mercadoria; frete tributado deve vir já somado no frete.
    return packages, packages * offer.package_price * (1 + offer.tax_percent / 100) + offer.shipping
