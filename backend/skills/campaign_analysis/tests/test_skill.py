from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["campaign_analysis"]


def run(arguments: dict[str, Any], text: str = "") -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": text, "R1": text})["result"]
    return result


SOURCES = ["pedido"]


def campaigns(*items: tuple[str, float, float, float, float, float | None]) -> dict[str, Any]:
    fields = ("name", "cost", "impressions", "clicks", "conversions", "revenue")
    rows = [dict(zip(fields, item, strict=True)) for item in items]
    return {"sources": SOURCES, "currency": "BRL", "campaigns": rows}


def test_calculates_rates_and_the_total_from_the_sums() -> None:
    result = run(campaigns(("A", 500, 20000, 800, 40, 2400), ("B", 300, 50000, 600, 20, 200)))
    first = result["campaigns"][0]
    assert (first["click_rate_percent"], first["cost_per_click"]) == (4, 0.63)
    assert (first["cost_per_conversion"], first["return_on_ad_spend"]) == (12.5, 4.8)
    # 800 / 60, e não a média entre 12,50 e 15,00.
    assert result["total"]["cost_per_conversion"] == 13.33
    assert result["lowest_cost_per_conversion"] == "A"


def test_few_conversions_are_not_compared() -> None:
    result = run(campaigns(("Sorte", 1, 10, 5, 1, None), ("Sólida", 500, 9000, 500, 50, None)))
    assert result["lowest_cost_per_conversion"] == "Sólida"
    assert result["total"]["return_on_ad_spend"] is None


def test_a_campaign_without_clicks_has_no_rates() -> None:
    result = run(campaigns(("Nova", 10, 0, 0, 0, 0)))
    item = result["campaigns"][0]
    assert item["click_rate_percent"] is None and item["cost_per_click"] is None
    assert result["without_conversions"] == ["Nova"]


@pytest.mark.parametrize("counts", [(10, 11, 0), (10, 5, 6)])
def test_impossible_counts_are_refused(counts: tuple[int, int, int]) -> None:
    with pytest.raises(SkillError, match="há mais"):
        run(campaigns(("A", 1, *counts, None)))
