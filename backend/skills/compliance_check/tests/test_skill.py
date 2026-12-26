from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["compliance_check"]


def run(arguments: dict[str, Any], **texts: str) -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": "", **texts})["result"]
    return result


TEXTS = {
    "R1": "Todo reembolso exige nota fiscal.",
    "R2": "O pedido 7 foi pago sem nota fiscal.",
}


def check(**changes: Any) -> dict[str, Any]:
    item = {**SKILL.example["arguments"]["items"][0], **changes}
    return run({"items": [item]}, **TEXTS)


def test_a_proven_violation_stands() -> None:
    result = check()
    assert (result["violates"], result["violations"]) == (1, ["Reembolso exige nota fiscal"])


@pytest.mark.parametrize("verdict", ["meets", "violates"])
def test_without_proof_the_verdict_becomes_unclear(verdict: str) -> None:
    result = check(verdict=verdict, practice_quote=None)["items"][0]
    assert (result["verdict"], result["changed_because"]) == ("unclear", "practice_not_found")


def test_an_invented_rule_is_not_a_rule() -> None:
    result = check(rule_quote="reembolso exige três assinaturas")["items"][0]
    assert result["changed_because"] == "rule_not_found"


def test_unclear_needs_no_practice() -> None:
    result = check(verdict="unclear", practice_quote=None)
    assert (result["unclear"], result["items"][0]["changed_because"]) == (1, None)


def test_an_unknown_source_is_refused() -> None:
    with pytest.raises(SkillError):
        check(sources=["R9"])
