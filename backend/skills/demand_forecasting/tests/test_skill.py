from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["demand_forecasting"]


def run(arguments: dict[str, Any], text: str = "") -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": text, "R1": text})["result"]
    return result


SOURCES = ["pedido"]


def demand(history: list[float], season: int | None = None) -> dict[str, Any]:
    return {
        "sources": SOURCES,
        "item": "Caneca",
        "history": history,
        "season_length": season,
        "periods_ahead": 3,
    }


def test_repeats_the_cycle_when_it_fits_best() -> None:
    result = run(demand([10, 50, 10, 50, 10, 50, 10, 50], season=2))
    assert result["method"] == "mesmo período do ciclo anterior"
    assert [point["units"] for point in result["projection"]] == [10, 50, 10]


def test_ignores_a_cycle_without_two_full_turns() -> None:
    result = run(demand([10, 50, 10, 50, 10], season=4))
    assert "mesmo período do ciclo anterior" not in [m["method"] for m in result["compared"]]
    assert any("dois ciclos" in note for note in result["notes"])


def test_a_falling_trend_never_becomes_negative() -> None:
    result = run(demand([40, 30, 20, 10, 0]))
    assert [point["units"] for point in result["projection"]] == [0, 0, 0]
    assert result["periods_without_demand"] == 1


def test_warns_about_sporadic_demand() -> None:
    assert any("esporádica" in note for note in run(demand([0, 5, 0, 0, 7]))["notes"])


def test_impossible_cycles_are_refused() -> None:
    with pytest.raises(SkillError, match="2 a 52"):
        run(demand([1, 2, 3, 4], season=0))
