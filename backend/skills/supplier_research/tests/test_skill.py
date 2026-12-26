from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["supplier_research"]


def run(arguments: dict[str, Any], **texts: str) -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": "", **texts})["result"]
    return result


def supplier(name: str, price: float | None, days: float | None, met: bool | None = True) -> Any:
    return {
        "name": name,
        "price": price,
        "delivery_days": days,
        "payment_days": 30,
        "meets": [met],
    }


def choose(*suppliers: Any, weights: tuple[int, int, int] = (5, 5, 0)) -> dict[str, Any]:
    return run(
        {
            "sources": ["pedido"],
            "currency": "BRL",
            "requirements": ["Nota fiscal"],
            "weights": dict(zip(("price", "delivery", "payment"), weights, strict=True)),
            "suppliers": list(suppliers),
        }
    )


def test_the_best_of_each_criterion_is_the_reference() -> None:
    result = choose(supplier("A", 100, 10), supplier("B", 200, 5))
    assert [item["score"] for item in result["suppliers"]] == [75, 75]


def test_who_fails_a_requirement_is_excluded_even_if_cheaper() -> None:
    result = choose(supplier("Barato", 1, 1, met=False), supplier("Certo", 100, 10))
    assert result["best"] == "Certo"
    assert result["suppliers"][1]["fails"] == ["Nota fiscal"]


def test_missing_information_never_wins() -> None:
    result = choose(supplier("A", 1, None), supplier("B", 100, 10), supplier("C", 1, 1, None))
    assert result["best"] == "B"
    unknown = next(item for item in result["suppliers"] if item["name"] == "A")
    assert (unknown["status"], unknown["known_percent"]) == ("to_confirm", 50)


def test_no_weights_is_refused() -> None:
    with pytest.raises(SkillError, match="peso"):
        choose(supplier("A", 1, 1), supplier("B", 1, 1), weights=(0, 0, 0))
