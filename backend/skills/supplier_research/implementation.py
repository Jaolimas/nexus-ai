from decimal import Decimal
from typing import Annotated, Literal

from backend.skills.contracts import (
    Number,
    Positive,
    SkillContext,
    SkillError,
    SkillModel,
    SkillOutput,
    Sources,
    Text,
    between,
    percent,
    rounded,
    size,
)

Weight = Annotated[int, between(0, 10)]
Status = Literal["eligible", "to_confirm", "excluded"]


class Weights(SkillModel):
    price: Weight
    delivery: Weight
    payment: Weight


class Supplier(SkillModel):
    name: Text
    price: Positive | None
    delivery_days: Positive | None
    # Prazo que o fornecedor dá para pagar.
    payment_days: Positive | None
    # Uma resposta por exigência, na ordem delas. Nula quando não se sabe.
    meets: list[bool | None]


class Input(SkillModel):
    sources: Sources
    currency: Text
    requirements: Annotated[list[Text], size(0, 12)]
    weights: Weights
    suppliers: Annotated[list[Supplier], size(2, 40)]


class SupplierResult(SkillModel):
    name: str
    status: Status
    score: Number
    # Parte do peso que tem informação.
    known_percent: Number
    fails: list[str]
    to_confirm: list[str]


class Output(SkillOutput):
    suppliers: list[SupplierResult]
    best: str | None


def run(data: Input, _: SkillContext) -> Output:
    whole = data.weights.price + data.weights.delivery + data.weights.payment
    if not whole:
        raise SkillError("invalid_input", "Dê peso a pelo menos um critério.")
    results = [_score(supplier, data, Decimal(whole)) for supplier in data.suppliers]
    order: tuple[Status, ...] = ("eligible", "to_confirm", "excluded")
    results.sort(key=lambda item: (order.index(item.status), -item.score))
    return Output(
        suppliers=results,
        best=next((item.name for item in results if item.status == "eligible"), None),
        notes=[
            "A pontuação compara os fornecedores entre si; 100 é o melhor de cada critério.",
            "Preços e prazos são os declarados. Peça proposta por escrito antes de decidir.",
        ],
    )


def _score(supplier: Supplier, data: Input, whole: Decimal) -> SupplierResult:
    if len(supplier.meets) != len(data.requirements):
        raise SkillError(
            "invalid_input", f"{supplier.name}: envie uma resposta, ou nulo, por exigência."
        )
    prices = [item.price for item in data.suppliers if item.price]
    deliveries = [item.delivery_days for item in data.suppliers if item.delivery_days]
    payments = [item.payment_days for item in data.suppliers if item.payment_days]
    parts = []
    if supplier.price:
        parts.append((data.weights.price, min(prices) / supplier.price))
    if supplier.delivery_days:
        parts.append((data.weights.delivery, min(deliveries) / supplier.delivery_days))
    if supplier.payment_days:
        parts.append((data.weights.payment, supplier.payment_days / max(payments)))
    known = Decimal(sum(weight for weight, _ in parts))
    points = sum((weight * value for weight, value in parts), Decimal(0))
    answers = list(zip(data.requirements, supplier.meets, strict=True))
    fails = [text for text, met in answers if met is False]
    pending = [text for text, met in answers if met is None]
    status: Status = (
        "excluded" if fails else "to_confirm" if pending or known < whole else "eligible"
    )
    return SupplierResult(
        name=supplier.name,
        status=status,
        score=rounded(points / known * 100, 1) if known else Decimal(0),
        known_percent=percent(known, whole) or Decimal(0),
        fails=fails,
        to_confirm=pending,
    )
