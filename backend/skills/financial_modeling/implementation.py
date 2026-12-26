from decimal import Decimal, DecimalException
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


class Period(SkillModel):
    label: Text
    revenue: Amount
    variable_costs: Amount
    fixed_costs: Amount
    investment: Amount


class Input(SkillModel):
    sources: Sources
    currency: Text
    opening_cash: Number
    # Taxa por período, na mesma duração dos períodos. Nula quando não foi informada.
    discount_rate_percent: Amount | None
    periods: Annotated[list[Period], size(1, 60)]


class PeriodResult(SkillModel):
    label: str
    contribution_margin: Number
    contribution_margin_percent: Number | None
    operating_result: Number
    cash_flow: Number
    closing_cash: Number
    break_even_revenue: Number | None


class Output(SkillOutput):
    currency: str
    periods: list[PeriodResult]
    total_revenue: Number
    total_costs: Number
    total_investment: Number
    total_result: Number
    result_margin_percent: Number | None
    lowest_cash: Number
    lowest_cash_period: str
    # Primeiro período em que o fluxo acumulado cobre tudo o que foi gasto.
    payback_period: str | None
    net_present_value: Number | None


def run(data: Input, _: SkillContext) -> Output:
    cash, accumulated, present = data.opening_cash, Decimal(0), Decimal(0)
    rate = None if data.discount_rate_percent is None else 1 + data.discount_rate_percent / 100
    results: list[PeriodResult] = []
    payback: str | None = None
    for position, period in enumerate(data.periods, start=1):
        margin = period.revenue - period.variable_costs
        operating = margin - period.fixed_costs
        flow = operating - period.investment
        was_negative = accumulated < 0
        cash, accumulated = cash + flow, accumulated + flow
        if was_negative and accumulated >= 0:
            payback = period.label
        elif accumulated < 0:
            payback = None
        if rate:
            try:
                present += flow / rate**position
            except DecimalException as error:
                raise SkillError("invalid_input", "A taxa de desconto é alta demais.") from error
        results.append(
            PeriodResult(
                label=period.label,
                contribution_margin=rounded(margin),
                contribution_margin_percent=percent(margin, period.revenue),
                operating_result=rounded(operating),
                cash_flow=rounded(flow),
                closing_cash=rounded(cash),
                break_even_revenue=rounded(period.fixed_costs * period.revenue / margin)
                if margin > 0
                else None,
            )
        )
    lowest = min(results, key=lambda item: item.closing_cash)
    revenue = sum((period.revenue for period in data.periods), Decimal(0))
    costs = sum((item.variable_costs + item.fixed_costs for item in data.periods), Decimal(0))
    investment = sum((period.investment for period in data.periods), Decimal(0))
    notes = ["O modelo supõe recebimento e pagamento no mesmo período e não calcula impostos."]
    if lowest.closing_cash < 0:
        first = next(item.label for item in results if item.closing_cash < 0)
        notes.append(f"O caixa fica negativo a partir de {first}: falta dinheiro para o plano.")
    if rate is None:
        notes.append("Sem taxa de desconto, o valor presente não foi calculado.")
    if any(item.contribution_margin < 0 for item in results):
        notes.append("Há períodos em que vender mais aumenta o prejuízo.")
    return Output(
        currency=data.currency,
        periods=results,
        total_revenue=revenue,
        total_costs=costs,
        total_investment=investment,
        total_result=revenue - costs,
        result_margin_percent=percent(revenue - costs, revenue),
        lowest_cash=lowest.closing_cash,
        lowest_cash_period=lowest.label,
        payback_period=payback,
        net_present_value=None if rate is None else rounded(present),
        notes=notes,
    )
