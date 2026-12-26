"""Preços por modelo, usados para limitar e estimar gastos.

Fonte: https://platform.claude.com/docs/en/about-claude/pricing, consultada em 2026-12-26 (US$ por
milhão de tokens; gravação de cache com validade de 5 minutos). A fatura é a referência final.
"""

from dataclasses import dataclass
from decimal import ROUND_UP, Decimal

from backend.ai.ports import TokenUsage

_MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class Rates:
    input: Decimal
    cached: Decimal
    cache_write: Decimal
    output: Decimal


@dataclass(frozen=True)
class ModelPrice:
    rates: Rates
    # Acima deste tamanho de entrada, a chamada inteira usa a segunda tabela.
    long_from: int | None = None
    long_rates: Rates | None = None

    def _rates(self, input_tokens: int) -> Rates:
        if self.long_from is not None and self.long_rates and input_tokens > self.long_from:
            return self.long_rates
        return self.rates

    def cost(self, usage: TokenUsage) -> Decimal:
        rates = self._rates(usage.input_tokens)
        regular = max(usage.input_tokens - usage.cached_tokens - usage.cache_write_tokens, 0)
        total = (
            regular * rates.input
            + usage.cached_tokens * rates.cached
            + usage.cache_write_tokens * rates.cache_write
            + usage.output_tokens * rates.output
        )
        return (total / _MILLION).quantize(Decimal("0.000001"), ROUND_UP)

    def affordable_output(self, budget: Decimal, input_tokens: int) -> int:
        """Quantos tokens de saída cabem no orçamento, supondo a entrada pelo maior preço."""
        rates = self._rates(input_tokens)
        remaining = budget * _MILLION - input_tokens * max(rates.input, rates.cache_write)
        return max(int(remaining / rates.output), 0)


def _rates(input_: str, cached: str, cache_write: str, output: str) -> Rates:
    return Rates(Decimal(input_), Decimal(cached), Decimal(cache_write), Decimal(output))


PRICES: dict[str, ModelPrice] = {
    "claude-haiku-5-5": ModelPrice(
        _rates("0.10", "0.01", "0.125", "0.50"),
        long_from=100_000,
        long_rates=_rates("0.50", "0.05", "0.625", "2.50"),
    ),
    "claude-sonnet-5-6": ModelPrice(_rates("2", "0.10", "2.50", "10")),
    "claude-opus-5-6": ModelPrice(_rates("4", "0.20", "5", "20")),
}
