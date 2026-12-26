"""Leitura de textos em português."""

import re
import unicodedata
from collections.abc import Iterable

_BREAK = re.compile(r"(?<=[.!?;])\s+(?=[\"“(\[]?[A-ZÀ-Ý0-9])|\n+")


def sentences(text: str) -> list[str]:
    return [part.strip() for part in _BREAK.split(text) if part.strip()]


def comparable(text: str) -> str:
    """Ignora caixa, acentos, aspas e espaços: diferenças que não mudam o que foi dito."""
    plain = unicodedata.normalize("NFKD", text.casefold())
    kept = "".join(mark for mark in plain if not unicodedata.combining(mark))
    return " ".join(re.sub(r"[\"'“”‘’«»*_`]", "", kept).split())


def digits_only(text: str) -> str:
    return re.sub(r"\D", "", text)


def valid_cpf(digits: str) -> bool:
    return _checked(digits, 11, (range(10, 1, -1), range(11, 1, -1)))


def valid_cnpj(digits: str) -> bool:
    first = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
    return _checked(digits, 14, (first, (6, *first)))


def _checked(digits: str, length: int, weights: tuple[Iterable[int], Iterable[int]]) -> bool:
    if len(digits) != length or len(set(digits)) == 1:
        return False
    for position, factors in enumerate(weights, start=length - 2):
        total = sum(int(d) * f for d, f in zip(digits, factors, strict=False))
        if int(digits[position]) != (total * 10 % 11) % 10:
            return False
    return True
