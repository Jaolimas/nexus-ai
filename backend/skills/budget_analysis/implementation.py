from decimal import Decimal
from typing import Annotated, Literal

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

Status = Literal["favorable", "within_tolerance", "unfavorable", "unplanned"]


class Line(SkillModel):
    category: Text
    kind: Literal["expense", "revenue"]
    planned: Amount
    actual: Amount


class Input(SkillModel):
    sources: Sources
    currency: Text
    tolerance_percent: Amount
    lines: Annotated[list[Line], size(1, 100)]


class LineResult(SkillModel):
    category: str
    kind: Literal["expense", "revenue"]
    planned: Number
    actual: Number
    variance: Number
    variance_percent: Number | None
    status: Status


class Output(SkillOutput):
    currency: str
    lines: list[LineResult]
    planned_expenses: Number
    actual_expenses: Number
    planned_revenue: Number
    actual_revenue: Number
    planned_result: Number
    actual_result: Number
    needs_attention: list[str]


def run(data: Input, _: SkillContext) -> Output:
    keys = [(line.kind, line.category.lower()) for line in data.lines]
    if len(set(keys)) != len(keys):
        raise SkillError("invalid_input", "Há categorias repetidas. Some-as antes de enviar.")
    lines = [_compare(line, data.tolerance_percent) for line in data.lines]
    # O maior desvio em dinheiro vem primeiro: é ele que muda o resultado.
    bad = sorted(
        (line for line in lines if line.status in ("unfavorable", "unplanned")),
        key=lambda line: -abs(line.variance),
    )

    def total(kind: str, field: str) -> Decimal:
        return sum((getattr(line, field) for line in data.lines if line.kind == kind), Decimal(0))

    planned_expenses, actual_expenses = total("expense", "planned"), total("expense", "actual")
    planned_revenue, actual_revenue = total("revenue", "planned"), total("revenue", "actual")
    notes = ["Compara planejado e realizado do mesmo período; não explica a causa do desvio."]
    if not any(line.kind == "revenue" for line in data.lines):
        notes.append("Nenhuma receita foi informada: o resultado mostra só despesas.")
    return Output(
        currency=data.currency,
        lines=lines,
        planned_expenses=planned_expenses,
        actual_expenses=actual_expenses,
        planned_revenue=planned_revenue,
        actual_revenue=actual_revenue,
        planned_result=planned_revenue - planned_expenses,
        actual_result=actual_revenue - actual_expenses,
        needs_attention=[line.category for line in bad],
        notes=notes,
    )


def _compare(line: Line, tolerance: Decimal) -> LineResult:
    variance = line.actual - line.planned
    status: Status
    if line.planned == 0 and line.actual > 0 and line.kind == "expense":
        status = "unplanned"
    elif abs(variance) * 100 <= tolerance * line.planned:
        status = "within_tolerance"
    else:
        # Gastar menos e receber mais são bons desvios.
        good = variance > 0 if line.kind == "revenue" else variance < 0
        status = "favorable" if good else "unfavorable"
    return LineResult(
        category=line.category,
        kind=line.kind,
        planned=line.planned,
        actual=line.actual,
        variance=rounded(variance),
        variance_percent=percent(variance, line.planned),
        status=status,
    )
