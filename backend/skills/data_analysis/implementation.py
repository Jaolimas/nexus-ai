from collections import Counter, defaultdict
from decimal import Decimal
from statistics import median
from typing import Annotated, Literal

from backend.skills.contracts import (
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

Cell = str | Number | None


class Input(SkillModel):
    sources: Sources
    columns: Annotated[list[Text], size(1, 20)]
    rows: Annotated[list[list[Cell]], size(1, 500)]
    # Soma `metric` para cada valor de `group_by`. Nulos dispensam o agrupamento.
    group_by: str | None
    metric: str | None


class Column(SkillModel):
    name: str
    kind: Literal["number", "text", "mixed", "empty"]
    missing: int
    distinct: int
    minimum: Number | None
    maximum: Number | None
    total: Number | None
    mean: Number | None
    median: Number | None
    most_common: list[str]


class Group(SkillModel):
    value: str
    rows: int
    total: Number
    mean: Number | None
    share_percent: Number | None


class Output(SkillOutput):
    rows: int
    repeated_rows: int
    columns: list[Column]
    groups: list[Group]


def run(data: Input, _: SkillContext) -> Output:
    names = data.columns
    if len(set(names)) != len(names):
        raise SkillError("invalid_input", "Há colunas com o mesmo nome.")
    for position, row in enumerate(data.rows, start=1):
        if len(row) != len(names):
            raise SkillError(
                "invalid_input",
                f"A linha {position} tem {len(row)} valores para {len(names)} colunas.",
            )
    columns = [_describe(name, [row[i] for row in data.rows]) for i, name in enumerate(names)]
    repeated = len(data.rows) - len({tuple(row) for row in data.rows})
    notes = []
    if repeated:
        notes.append(f"Linhas idênticas a outra, contadas nos totais: {repeated}.")
    for column in columns:
        if column.missing:
            notes.append(f"{column.name}: valores ausentes, fora dos cálculos: {column.missing}.")
        if column.kind == "mixed":
            notes.append(f"{column.name} mistura números e textos; não foi somada.")
    return Output(
        rows=len(data.rows),
        repeated_rows=repeated,
        columns=columns,
        groups=_groups(data),
        notes=notes,
    )


def _describe(name: str, cells: list[Cell]) -> Column:
    filled = [cell for cell in cells if cell is not None and cell != ""]
    numbers = [cell for cell in filled if isinstance(cell, Decimal)]
    kind: Literal["number", "text", "mixed", "empty"] = (
        "empty"
        if not filled
        else "number"
        if len(numbers) == len(filled)
        else "mixed"
        if numbers
        else "text"
    )
    numeric = kind == "number"
    total = sum(numbers, Decimal(0))
    return Column(
        name=name,
        kind=kind,
        missing=len(cells) - len(filled),
        distinct=len(set(filled)),
        minimum=min(numbers) if numeric else None,
        maximum=max(numbers) if numeric else None,
        total=total if numeric else None,
        mean=rounded(total / len(numbers)) if numeric else None,
        median=rounded(median(numbers)) if numeric else None,
        most_common=[]
        if numeric
        else [f"{value} ({times})" for value, times in Counter(filled).most_common(5)],
    )


def _groups(data: Input) -> list[Group]:
    if data.group_by is None or data.metric is None:
        return []
    for name in (data.group_by, data.metric):
        if name not in data.columns:
            raise SkillError("invalid_input", f"A coluna {name} não existe.")
    key, metric = data.columns.index(data.group_by), data.columns.index(data.metric)
    values: dict[str, list[Decimal]] = defaultdict(list)
    sizes: Counter[str] = Counter()
    for row in data.rows:
        label = "(vazio)" if row[key] in (None, "") else str(row[key])
        sizes[label] += 1
        cell = row[metric]
        if isinstance(cell, Decimal):
            values[label].append(cell)
        elif cell not in (None, ""):
            raise SkillError("invalid_input", f"{data.metric} tem valores que não são números.")
    totals = {label: sum(values[label], Decimal(0)) for label in sizes}
    whole = sum(totals.values(), Decimal(0))
    # Com valores negativos, a participação no total não significa nada.
    shareable = all(total >= 0 for total in totals.values())
    return [
        Group(
            value=label,
            rows=sizes[label],
            total=total,
            mean=rounded(total / len(values[label])) if values[label] else None,
            share_percent=percent(total, whole) if shareable else None,
        )
        for label, total in sorted(totals.items(), key=lambda item: -item[1])
    ]
