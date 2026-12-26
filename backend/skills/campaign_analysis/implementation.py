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
    percent,
    rounded,
    size,
)

# Abaixo disto, um ou dois resultados a mais mudam a taxa por completo.
_ENOUGH_CONVERSIONS = 10


class Campaign(SkillModel):
    name: Text
    cost: Amount
    impressions: Amount
    clicks: Amount
    conversions: Amount
    # Receita atribuída à campanha. Nula quando não é medida.
    revenue: Amount | None


class Input(SkillModel):
    sources: Sources
    currency: Text
    campaigns: Annotated[list[Campaign], size(1, 100)]


class CampaignResult(SkillModel):
    name: str
    click_rate_percent: Number | None
    cost_per_click: Number | None
    conversion_rate_percent: Number | None
    cost_per_conversion: Number | None
    return_on_ad_spend: Number | None
    enough_data: bool


class Output(SkillOutput):
    currency: str
    campaigns: list[CampaignResult]
    total: CampaignResult
    total_cost: Number
    # Só entre campanhas com conversões suficientes para comparar.
    lowest_cost_per_conversion: str | None
    without_conversions: list[str]


def run(data: Input, _: SkillContext) -> Output:
    for item in data.campaigns:
        if item.clicks > item.impressions:
            raise SkillError("invalid_input", f"{item.name}: há mais cliques que impressões.")
        if item.conversions > item.clicks:
            raise SkillError("invalid_input", f"{item.name}: há mais conversões que cliques.")
    results = [_measure(item) for item in data.campaigns]
    revenues = [item.revenue for item in data.campaigns if item.revenue is not None]
    complete = len(revenues) == len(data.campaigns)

    def total(field: str) -> Decimal:
        return sum((getattr(item, field) for item in data.campaigns), Decimal(0))

    whole = Campaign(
        name="Total",
        cost=total("cost"),
        impressions=total("impressions"),
        clicks=total("clicks"),
        conversions=total("conversions"),
        revenue=sum(revenues, Decimal(0)) if complete else None,
    )
    comparable = [
        (item.cost_per_conversion, item.name)
        for item in results
        if item.enough_data and item.cost_per_conversion is not None
    ]
    notes = ["Os resultados dependem de como a plataforma atribui conversões."]
    if weak := [item.name for item in results if not item.enough_data]:
        notes.append(
            f"Menos de {_ENOUGH_CONVERSIONS} conversões em: {', '.join(weak)}. "
            "É cedo para concluir."
        )
    if not complete:
        notes.append("Falta receita em alguma campanha: o retorno total não foi calculado.")
    return Output(
        currency=data.currency,
        campaigns=results,
        total=_measure(whole),
        total_cost=whole.cost,
        lowest_cost_per_conversion=min(comparable)[1] if comparable else None,
        without_conversions=[
            item.name for item in data.campaigns if item.cost > 0 and item.conversions == 0
        ],
        notes=notes,
    )


def _measure(item: Campaign) -> CampaignResult:
    return CampaignResult(
        name=item.name,
        click_rate_percent=percent(item.clicks, item.impressions),
        cost_per_click=rounded(item.cost / item.clicks) if item.clicks else None,
        conversion_rate_percent=percent(item.conversions, item.clicks),
        cost_per_conversion=rounded(item.cost / item.conversions) if item.conversions else None,
        return_on_ad_spend=rounded(item.revenue / item.cost)
        if item.revenue is not None and item.cost
        else None,
        enough_data=item.conversions >= _ENOUGH_CONVERSIONS,
    )
