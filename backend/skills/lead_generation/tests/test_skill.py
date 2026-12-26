from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["lead_generation"]


def run(arguments: dict[str, Any], **texts: str) -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": "", **texts})["result"]
    return result


TEXT = "A Padaria Sol abriu a terceira loja. A Padaria Lua vende pão artesanal."


def lead(company: str = "Padaria Sol", **changes: Any) -> dict[str, Any]:
    return {
        "company": company,
        "segment": "Padarias",
        "quote": "abriu a terceira loja",
        "contact": None,
        "meets": [True],
        "sources": ["R1"],
        **changes,
    }


def check(*leads: dict[str, Any]) -> dict[str, Any]:
    return run({"requirements": ["Tem loja"], "candidates": list(leads)}, R1=TEXT)


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"company": "Padaria Inventada"}, "not_in_source"),
        ({"quote": "faturou dez milhões"}, "not_in_source"),
        ({"contact": "maria.silva@sol.example"}, "personal_contact"),
        ({"contact": "(11) 98765-4321"}, "personal_contact"),
        ({"contact": "123.456.789-00"}, "personal_contact"),
        ({"meets": [False]}, "missing_requirement"),
    ],
)
def test_rejections(changes: dict[str, Any], reason: str) -> None:
    result = check(lead(**changes))
    assert [item["reason"] for item in result["rejected"]] == [reason]
    assert not result["accepted"]


def test_the_personal_contact_does_not_come_back() -> None:
    assert "maria" not in str(check(lead(contact="maria.silva@sol.example")))


def test_company_channels_are_accepted_and_doubts_are_listed() -> None:
    accepted = check(lead(contact="contato@sol.example", meets=[None]))["accepted"][0]
    assert (accepted["contact"], accepted["to_confirm"]) == ("contato@sol.example", ["Tem loja"])


def test_the_same_company_counts_once() -> None:
    result = check(lead(), lead(company="padaria sol"))
    assert [item["reason"] for item in result["rejected"]] == ["duplicate"]


def test_answers_must_match_the_requirements() -> None:
    with pytest.raises(SkillError, match="por exigência"):
        check(lead(meets=[]))
