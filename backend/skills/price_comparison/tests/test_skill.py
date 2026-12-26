from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["price_comparison"]


def run(arguments: dict[str, Any], text: str = "") -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": text, "R1": text})["result"]
    return result


SOURCES = ["pedido"]


def offers(*items: tuple[str, float, float, float, float, float | None]) -> dict[str, Any]:
    fields = (
        "supplier",
        "package_price",
        "units_per_package",
        "shipping",
        "tax_percent",
        "delivery_days",
    )
    return {
        "sources": SOURCES,
        "currency": "BRL",
        "units_needed": 250,
        "deadline_days": 10,
        "offers": [dict(zip(fields, item, strict=True)) for item in items],
    }


def test_the_lowest_package_price_is_not_always_the_cheapest() -> None:
    result = run(offers(("A", 90, 100, 35, 0, 15), ("B", 52, 50, 20, 0, 5)))
    assert [(o["supplier"], o["total_cost"]) for o in result["offers"]] == [("B", 280), ("A", 305)]
    assert result["offers"][1]["leftover_units"] == 50
    assert (result["cheapest_within_deadline"], result["possible_saving"]) == ("B", 25)


def test_tax_applies_to_goods_and_not_to_shipping() -> None:
    assert run(offers(("A", 100, 250, 10, 10, None)))["offers"][0]["total_cost"] == 120


def test_a_missing_deadline_is_not_a_yes() -> None:
    result = run(offers(("A", 1, 1, 0, 0, None), ("B", 9, 1, 0, 0, 30)))
    assert [offer["meets_deadline"] for offer in result["offers"]] == [None, False]
    assert result["cheapest_within_deadline"] is None


def test_empty_packages_are_refused() -> None:
    with pytest.raises(SkillError, match="maior que zero"):
        run(offers(("A", 1, 0, 0, 0, None)))
