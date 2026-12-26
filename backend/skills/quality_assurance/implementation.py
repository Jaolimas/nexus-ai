from decimal import Decimal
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
    size,
)

Priority = Literal["high", "medium", "low"]
Result = Literal["passed", "failed", "blocked", "not_run"]


class Case(SkillModel):
    name: Text
    # Números dos requisitos que o teste cobre; 1 é o primeiro.
    requirements: Annotated[list[int], size(1, 20)]
    priority: Priority
    result: Result


class Input(SkillModel):
    sources: Sources
    requirements: Annotated[list[Text], size(1, 60)]
    cases: Annotated[list[Case], size(1, 200)]


class Output(SkillOutput):
    decision: Literal["ready", "not_ready", "insufficient_evidence"]
    covered_percent: Number
    executed_percent: Number
    # Entre os executados. Nulo quando nenhum foi.
    passed_percent: Number | None
    uncovered: list[str]
    failed: list[str]
    pending_high: list[str]


def run(data: Input, _: SkillContext) -> Output:
    covered: set[int] = set()
    for case in data.cases:
        if any(not 1 <= number <= len(data.requirements) for number in case.requirements):
            raise SkillError("invalid_input", f"{case.name}: aponta um requisito que não existe.")
        covered.update(case.requirements)
    executed = [case for case in data.cases if case.result in ("passed", "failed")]
    failed = [case for case in executed if case.result == "failed"]
    pending = [case for case in data.cases if case not in executed and case.priority == "high"]
    uncovered = [
        text for number, text in enumerate(data.requirements, start=1) if number not in covered
    ]
    decision: Literal["ready", "not_ready", "insufficient_evidence"] = "ready"
    if any(case.priority == "high" for case in failed):
        decision = "not_ready"
    elif uncovered or pending or not executed:
        decision = "insufficient_evidence"
    return Output(
        decision=decision,
        covered_percent=percent(Decimal(len(covered)), Decimal(len(data.requirements)))
        or Decimal(0),
        executed_percent=percent(Decimal(len(executed)), Decimal(len(data.cases))) or Decimal(0),
        passed_percent=percent(Decimal(len(executed) - len(failed)), Decimal(len(executed))),
        uncovered=uncovered,
        failed=[case.name for case in failed],
        pending_high=[case.name for case in pending],
        notes=[
            "Usa os resultados informados; não executa testes.",
            "Um requisito coberto tem ao menos um teste, o que não garante que o teste basta.",
        ],
    )
