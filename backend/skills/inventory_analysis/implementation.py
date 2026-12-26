from decimal import ROUND_CEILING, Decimal
from typing import Annotated, Literal

from backend.skills.contracts import (
    Amount,
    Number,
    SkillContext,
    SkillModel,
    SkillOutput,
    Sources,
    Text,
    between,
    rounded,
    size,
)

Status = Literal["out_of_stock", "order_now", "ok", "excess", "no_demand"]


class Item(SkillModel):
    name: Text
    on_hand: Amount
    on_order: Amount
    unit_cost: Amount
    daily_demand: Amount
    lead_time_days: Amount
    safety_days: Amount


class Input(SkillModel):
    sources: Sources
    currency: Text
    # Quantos dias de venda cada compra deve cobrir.
    cover_days: Annotated[int, between(1, 365)]
    items: Annotated[list[Item], size(1, 200)]


class ItemResult(SkillModel):
    name: str
    status: Status
    days_of_stock: Number | None
    reorder_point: Number
    suggested_order: Number
    suggested_order_cost: Number
    stock_value: Number
    # A: os itens que somam 80% do valor consumido; B: até 95%; C: o restante.
    value_class: Literal["A", "B", "C"]


class Output(SkillOutput):
    currency: str
    items: list[ItemResult]
    stock_value: Number
    suggested_purchases: Number
    urgent: list[str]


def run(data: Input, _: SkillContext) -> Output:
    classes = _classes(data.items)
    results = [
        _review(item, data.cover_days, classes[position])
        for position, item in enumerate(data.items)
    ]
    notes = [
        "Supõe demanda constante. Lote mínimo, desconto por volume e validade não entram na conta.",
        "A compra é uma sugestão: nada foi pedido a fornecedores.",
    ]
    if any(item.safety_days == 0 for item in data.items):
        notes.append("Há itens sem estoque de segurança: qualquer atraso causa falta.")
    return Output(
        currency=data.currency,
        items=results,
        stock_value=sum((item.stock_value for item in results), Decimal(0)),
        suggested_purchases=sum((item.suggested_order_cost for item in results), Decimal(0)),
        urgent=[item.name for item in results if item.status in ("out_of_stock", "order_now")],
        notes=notes,
    )


def _classes(items: list[Item]) -> list[Literal["A", "B", "C"]]:
    values = [item.daily_demand * item.unit_cost for item in items]
    whole = sum(values, Decimal(0))
    classes: list[Literal["A", "B", "C"]] = ["C"] * len(items)
    before = Decimal(0)
    for position in sorted(range(len(items)), key=lambda index: -values[index]):
        if values[position] and before < whole * 95 / 100:
            classes[position] = "A" if before < whole * 80 / 100 else "B"
        before += values[position]
    return classes


def _review(item: Item, cover: int, value_class: Literal["A", "B", "C"]) -> ItemResult:
    reorder = item.daily_demand * (item.lead_time_days + item.safety_days)
    # O que já foi pedido evita comprar de novo, mas não atende quem compra hoje.
    position = item.on_hand + item.on_order
    order = Decimal(0)
    status: Status = "ok"
    if item.daily_demand == 0:
        status = "no_demand"
    elif position <= reorder:
        status = "order_now"
        order = (reorder + item.daily_demand * cover - position).to_integral_value(ROUND_CEILING)
    elif position > reorder + item.daily_demand * cover * 2:
        status = "excess"
    if item.on_hand == 0 and item.daily_demand > 0:
        status = "out_of_stock"
    return ItemResult(
        name=item.name,
        status=status,
        days_of_stock=rounded(item.on_hand / item.daily_demand, 1) if item.daily_demand else None,
        reorder_point=rounded(reorder, 1),
        suggested_order=order,
        suggested_order_cost=rounded(order * item.unit_cost),
        stock_value=rounded(item.on_hand * item.unit_cost),
        value_class=value_class,
    )
