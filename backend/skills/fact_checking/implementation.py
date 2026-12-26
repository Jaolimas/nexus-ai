from decimal import Decimal
from typing import Annotated, Literal

from backend.skills.contracts import (
    Number,
    SkillContext,
    SkillModel,
    SkillOutput,
    Sources,
    Text,
    percent,
    size,
)
from backend.skills.library.numbers import unsupported_numbers
from backend.skills.library.text import comparable

# Um trecho curto demais aparece em qualquer texto e não prova nada.
_SHORTEST_QUOTE = 12

Verdict = Literal["supported", "quote_not_found", "numbers_not_found", "no_quote"]


class Claim(SkillModel):
    statement: Text
    # Trecho copiado da fonte que sustenta a afirmação. Nulo quando não há.
    quote: str | None
    sources: Sources


class Input(SkillModel):
    claims: Annotated[list[Claim], size(1, 40)]


class ClaimResult(SkillModel):
    statement: str
    verdict: Verdict
    # Fontes citadas em que o trecho foi encontrado.
    found_in: list[str]
    missing_numbers: list[Number]


class Output(SkillOutput):
    claims: list[ClaimResult]
    supported: int
    supported_percent: Number | None
    to_review: list[str]


def run(data: Input, context: SkillContext) -> Output:
    results = [_check(claim, context) for claim in data.claims]
    supported = sum(result.verdict == "supported" for result in results)
    return Output(
        claims=results,
        supported=supported,
        supported_percent=percent(Decimal(supported), Decimal(len(results))),
        to_review=[item.statement for item in results if item.verdict != "supported"],
        notes=[
            "Confere se o trecho está na fonte e se traz os números da afirmação. "
            "Não avalia se a fonte está certa nem se a conclusão decorre do trecho.",
        ],
    )


def _check(claim: Claim, context: SkillContext) -> ClaimResult:
    texts = {source: context.text(source) for source in claim.sources}
    quote = comparable(claim.quote or "")
    found = [source for source, text in texts.items() if quote and quote in comparable(text)]
    # Os números precisam estar no próprio trecho. A fonte inteira não basta: um pedido que diz
    # "confira se são 10 dias" contém o 10 sem confirmar nada.
    missing = unsupported_numbers(claim.statement, claim.quote or "")
    verdict: Verdict
    if len(quote) < _SHORTEST_QUOTE:
        verdict, found = "no_quote", []
    elif not found:
        verdict = "quote_not_found"
    elif missing:
        verdict = "numbers_not_found"
    else:
        verdict = "supported"
    return ClaimResult(
        statement=claim.statement, verdict=verdict, found_in=found, missing_numbers=missing
    )
