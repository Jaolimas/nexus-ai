from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["financial_forecasting"]


def run(arguments: dict[str, Any], text: str = "") -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": text, "R1": text})["result"]
    return result


SOURCES = ["pedido"]


def series(history: list[float], **changes: Any) -> dict[str, Any]:
    base = {"sources": SOURCES, "currency": "BRL", "history": history}
    return {**base, "periods_ahead": 2, "scenarios": [], **changes}


def test_a_straight_line_is_continued_without_error() -> None:
    result = run(series([10, 20, 30, 40, 50]))
    assert result["method"] == "tendência linear"
    assert [point["value"] for point in result["projection"]] == [60, 70]
    assert (result["average_error"], result["total"], result["tested_periods"]) == (0, 130, 2)


def test_a_level_change_prefers_the_last_value() -> None:
    result = run(series([10, 10, 10, 90, 90, 90, 90]))
    assert result["method"] == "último valor"
    assert result["projection"][0]["low"] < 90 < result["projection"][0]["high"]


def test_scenarios_compound_the_supposed_growth() -> None:
    scenarios = [{"name": "Alta", "growth_percent": 10}]
    result = run(series([100, 100, 100, 100], scenarios=scenarios))
    assert result["scenarios"][0]["values"] == [110, 121]
    assert any("suposto" in note for note in result["notes"])


@pytest.mark.parametrize("growth", [-100, 1001])
def test_absurd_scenarios_are_refused(growth: int) -> None:
    with pytest.raises(SkillError):
        run(series([1, 2, 3, 4], scenarios=[{"name": "x", "growth_percent": growth}]))


def test_short_histories_are_refused() -> None:
    with pytest.raises(SkillError, match="de 4 a 120"):
        run(series([1, 2, 3]))
