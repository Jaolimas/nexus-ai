"""Encontra números em textos escritos à brasileira ou à americana."""

import re
from collections.abc import Iterable, Iterator
from decimal import Decimal
from typing import Any

_NUMBER = re.compile(r"(\d+(?:[.,]\d+)*)(?:\s?(%|mil\b|milh(?:ão|ões)\b|bilh(?:ão|ões)\b))?", re.I)
_SCALES = {"%": Decimal("0.01"), "mil": Decimal(10**3), "milh": Decimal(10**6)}
# Aparecem em todo cálculo e não dizem nada sobre a origem.
_TRIVIAL = {Decimal(0), Decimal(1)}


def _readings(token: str) -> set[Decimal]:
    """`1.200` pode ser mil e duzentos ou um e dois décimos: as duas leituras valem."""
    found = set()
    for thousands, point in ((".", ","), (",", ".")):
        whole, *fraction = token.split(point)
        groups = whole.split(thousands)
        grouped = len(groups) == 1 or all(len(group) == 3 for group in groups[1:])
        if len(fraction) > 1 or not grouped or thousands in "".join(fraction):
            continue
        found.add(Decimal("".join(groups) + "." + (fraction[0] if fraction else "0")))
    return found


def _mentions(text: str) -> Iterator[set[Decimal]]:
    """Cada número escrito, com tudo o que ele pode significar: `2 mil` é 2 e 2000."""
    for token, unit in _NUMBER.findall(text):
        values = _readings(token)
        unit = unit.lower()
        scale = _SCALES.get(unit) or _SCALES.get(unit[:4]) or (Decimal(10**9) if unit else None)
        yield values | {value * scale for value in values} if scale else values


def _known(text: str) -> set[Decimal]:
    return {value for values in _mentions(text) for value in values}


def missing_numbers(values: Iterable[Decimal], text: str) -> list[Decimal]:
    """Os valores que o texto não traz, sem considerar o sinal."""
    known = _known(text) | _TRIVIAL
    return list(dict.fromkeys(value for value in values if abs(value) not in known))


def unsupported_numbers(statement: str, text: str) -> list[Decimal]:
    """Os números escritos em uma afirmação que o texto não traz em nenhuma leitura."""
    known = _known(text) | _TRIVIAL
    return list(dict.fromkeys(max(v) for v in _mentions(statement) if v and not v & known))


def numbers_of(value: Any) -> Iterator[Decimal]:
    """Só os Decimal, que são os dados. Inteiros simples são ajustes, como quantos meses prever."""
    if isinstance(value, dict):
        for item in value.values():
            yield from numbers_of(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from numbers_of(item)
    elif isinstance(value, Decimal):
        yield value
