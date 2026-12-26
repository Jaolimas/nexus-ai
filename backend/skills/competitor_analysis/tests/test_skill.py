from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["competitor_analysis"]


def run(arguments: dict[str, Any], **texts: str) -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": "", **texts})["result"]
    return result


def company(name: str, price: float | None, *meets: bool | None, ours: bool = False) -> Any:
    return {"name": name, "is_ours": ours, "price": price, "meets": list(meets)}


def compare(*companies: Any) -> dict[str, Any]:
    criteria = ["Entrega", "Assinatura"]
    return run(
        {
            "sources": ["pedido"],
            "currency": "BRL",
            "criteria": criteria,
            "companies": list(companies),
        }
    )


def test_gaps_and_advantages() -> None:
    result = compare(
        company("Nós", 10, False, True, ours=True),
        company("A", 10, True, False),
        company("B", 10, False, False),
    )
    assert (result["gaps"], result["advantages"]) == (["Entrega"], ["Assinatura"])


def test_unknown_is_not_treated_as_missing() -> None:
    result = compare(company("Nós", 1, None, True, ours=True), company("A", 1, True, None))
    assert result["gaps"] == result["advantages"] == []
    assert result["companies"][0]["unknown"] == ["Entrega"]


def test_price_is_compared_with_the_median_of_the_others() -> None:
    result = compare(
        company("A", 150, True, True), company("B", 100, True, True), company("C", None, True, True)
    )
    differences = [item["price_difference_percent"] for item in result["companies"]]
    assert differences == [50, -33.33, None]


def test_wrong_number_of_answers_and_repeated_names_are_refused() -> None:
    with pytest.raises(SkillError, match="por critério"):
        compare(company("A", 1, True), company("B", 1, True, True))
    with pytest.raises(SkillError, match="repetidas"):
        compare(company("A", 1, True, True), company("a", 1, True, True))
