from typing import Annotated, Literal

from backend.skills.contracts import (
    SkillContext,
    SkillModel,
    SkillOutput,
    Sources,
    Text,
    size,
)
from backend.skills.library.evidence import quoted

Verdict = Literal["meets", "violates", "unclear"]
Reason = Literal["rule_not_found", "practice_not_found"]


class Item(SkillModel):
    rule: Text
    # Trecho da política ou norma, copiado da fonte.
    rule_quote: Text
    practice: Text
    # Trecho que mostra o que é feito hoje. Nulo quando não há registro.
    practice_quote: str | None
    verdict: Verdict
    sources: Sources


class Input(SkillModel):
    items: Annotated[list[Item], size(1, 40)]


class ItemResult(SkillModel):
    rule: str
    practice: str
    verdict: Verdict
    # Por que o veredito enviado foi trocado por "unclear".
    changed_because: Reason | None


class Output(SkillOutput):
    items: list[ItemResult]
    meets: int
    violates: int
    unclear: int
    violations: list[str]


def run(data: Input, context: SkillContext) -> Output:
    results = [_check(item, context) for item in data.items]
    count = {
        verdict: sum(item.verdict == verdict for item in results)
        for verdict in ("meets", "violates", "unclear")
    }
    return Output(
        items=results,
        **count,
        violations=[item.rule for item in results if item.verdict == "violates"],
        notes=[
            "Confere se a regra e a prática estão nas fontes. A comparação entre elas é sua.",
            "Só cobre as regras enviadas. Não substitui a avaliação de uma pessoa da área.",
        ],
    )


def _check(item: Item, context: SkillContext) -> ItemResult:
    texts = [context.text(source) for source in item.sources]
    reason: Reason | None = None
    if not any(quoted(item.rule_quote, text) for text in texts):
        reason = "rule_not_found"
    elif item.verdict != "unclear" and not any(quoted(item.practice_quote, t) for t in texts):
        reason = "practice_not_found"
    return ItemResult(
        rule=item.rule,
        practice=item.practice,
        verdict="unclear" if reason else item.verdict,
        changed_because=reason,
    )
