from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["financial_modeling"]


def run(arguments: dict[str, Any], text: str = "") -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": text, "R1": text})["result"]
    return result


SOURCES = ["pedido"]


def plan(*periods: tuple[float, float, float, float], **changes: Any) -> dict[str, Any]:
    fields = ("revenue", "variable_costs", "fixed_costs", "investment")
    rows = [
        {"label": f"M{i}", **dict(zip(fields, values, strict=True))}
        for i, values in enumerate(periods, start=1)
    ]
    base = {"sources": SOURCES, "currency": "BRL", "opening_cash": 100, "periods": rows}
    return {**base, "discount_rate_percent": None, **changes}


def test_calculates_margin_cash_and_payback() -> None:
    result = run(plan((0, 0, 50, 100), (200, 80, 50, 0), (300, 120, 50, 0)))
    assert [period["closing_cash"] for period in result["periods"]] == [-50, 20, 150]
    assert result["periods"][1]["contribution_margin_percent"] == 60
    # 50 de custo fixo com 60% de margem: 83,33 de receita empata.
    assert result["periods"][1]["break_even_revenue"] == 83.33
    assert (result["lowest_cash"], result["lowest_cash_period"]) == (-50, "M1")
    assert result["payback_period"] == "M3"
    assert (result["total_result"], result["net_present_value"]) == (150, None)
    assert any("negativo a partir de M1" in note for note in result["notes"])


def test_discounts_the_flows() -> None:
    result = run(plan((0, 0, 0, 100), (121, 0, 0, 0), discount_rate_percent=10))
    # -100/1,1 + 121/1,21
    assert result["net_present_value"] == 9.09


def test_a_plan_that_goes_back_to_loss_has_no_payback() -> None:
    result = run(plan((0, 0, 0, 10), (20, 0, 0, 0), (0, 0, 50, 0)))
    assert result["payback_period"] is None


def test_selling_at_a_loss_has_no_break_even() -> None:
    result = run(plan((100, 150, 10, 0)))
    assert result["periods"][0]["break_even_revenue"] is None
    assert any("aumenta o prejuízo" in note for note in result["notes"])


def test_negative_costs_are_refused() -> None:
    with pytest.raises(SkillError, match="maior ou igual a zero"):
        run(plan((100, -5, 0, 0)))
