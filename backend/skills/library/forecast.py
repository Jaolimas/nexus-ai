"""Projeção de séries curtas. Testa métodos simples no passado e usa o que errou menos."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal

Series = Sequence[Decimal]
Method = Callable[[Series, int], list[Decimal]]


def _last(history: Series, ahead: int) -> list[Decimal]:
    return [history[-1]] * ahead


def _average(history: Series, ahead: int) -> list[Decimal]:
    recent = history[-3:]
    return [sum(recent, Decimal(0)) / len(recent)] * ahead


def _trend(history: Series, ahead: int) -> list[Decimal]:
    count = len(history)
    middle = Decimal(count - 1) / 2
    mean = sum(history, Decimal(0)) / count
    spread = sum(((x - middle) ** 2 for x in range(count)), Decimal(0))
    slope = sum(((x - middle) * (y - mean) for x, y in enumerate(history)), Decimal(0)) / spread
    return [mean + slope * (count + step - middle) for step in range(ahead)]


def _seasonal(length: int) -> Method:
    def method(history: Series, ahead: int) -> list[Decimal]:
        season = history[-length:]
        return [season[step % length] for step in range(ahead)]

    return method


@dataclass(frozen=True)
class Forecast:
    method: str
    values: list[Decimal]
    # Erro médio de cada método ao prever um período à frente no próprio histórico.
    errors: dict[str, Decimal]
    tested: int

    @property
    def error(self) -> Decimal:
        return self.errors[self.method]


def forecast(history: Series, ahead: int, season: int | None = None) -> Forecast:
    methods: dict[str, Method] = {
        "último valor": _last,
        "média dos 3 últimos": _average,
        "tendência linear": _trend,
    }
    start = 3
    if season:
        methods["mesmo período do ciclo anterior"] = _seasonal(season)
        start = max(start, season)
    # Cada ponto a partir de `start` é previsto só com o que veio antes dele.
    cuts = range(start, len(history))
    errors = {
        name: sum((abs(method(history[:cut], 1)[0] - history[cut]) for cut in cuts), Decimal(0))
        / len(cuts)
        for name, method in methods.items()
    }
    best = min(errors, key=lambda name: errors[name])
    return Forecast(best, methods[best](history, ahead), errors, len(cuts))
