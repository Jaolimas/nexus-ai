from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["market_research"]


def run(arguments: dict[str, Any], **texts: str) -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": "", **texts})["result"]
    return result


def market(**changes: Any) -> dict[str, Any]:
    return {
        "sources": ["pedido"],
        "currency": "BRL",
        "unit": "pessoas",
        "universe": 1000,
        "filters": [],
        "yearly_spend": None,
        "shares": [],
        "history": [],
        **changes,
    }


def test_each_filter_applies_to_what_is_left() -> None:
    filters = [{"name": "A", "percent": 50}, {"name": "B", "percent": 10}]
    result = run(market(filters=filters, yearly_spend=20))
    assert [step["remaining"] for step in result["steps"]] == [500, 50]
    assert (result["reachable"], result["yearly_value"]) == (50, 1000)


def test_average_growth_is_compound() -> None:
    history = [{"period": str(year), "value": v} for year, v in ((1, 100), (2, 105), (3, 121))]
    result = run(market(history=history))
    assert (result["growth_percent"], result["average_growth_percent"]) == (21, 10)


def test_concentration_uses_only_known_shares() -> None:
    result = run(market(shares=[{"name": "A", "percent": 60}, {"name": "B", "percent": 20}]))
    assert (result["leader"], result["concentration_index"]) == ("A", 4000)
    assert any("não somam 100%" in note for note in result["notes"])


def test_without_data_there_is_no_answer_and_no_zero() -> None:
    result = run(market())
    assert result["yearly_value"] is result["leader"] is result["growth_percent"] is None


@pytest.mark.parametrize("percents", [(101,), (60, 50)])
def test_impossible_shares_are_refused(percents: tuple[int, ...]) -> None:
    with pytest.raises(SkillError):
        run(market(shares=[{"name": str(p), "percent": p} for p in percents]))
