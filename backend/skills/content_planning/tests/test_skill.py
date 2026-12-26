from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["content_planning"]


def run(arguments: dict[str, Any], text: str = "") -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": text, "R1": text})["result"]
    return result


SOURCES = ["pedido"]


def calendar(**changes: Any) -> dict[str, Any]:
    return {
        "sources": SOURCES,
        "start": "2027-01-04",
        "end": "2027-01-17",
        "channels": [
            {"name": "Blog", "weekdays": ["tue"], "hours_per_piece": 6},
            {"name": "Instagram", "weekdays": ["mon", "thu"], "hours_per_piece": 2},
        ],
        "topics": ["Um", "Dois", "Três", "Quatro"],
        "hours_available_per_week": 10,
        **changes,
    }


def test_builds_the_calendar_in_order_without_repeating_topics() -> None:
    result = run(calendar())
    assert [(item["day"], item["topic"]) for item in result["calendar"]] == [
        ("2027-01-04", "Um"),
        ("2027-01-05", "Dois"),
        ("2027-01-07", "Três"),
        ("2027-01-11", "Quatro"),
        ("2027-01-12", None),
        ("2027-01-14", None),
    ]
    assert (result["pieces_without_topic"], result["fits_capacity"]) == (2, True)
    assert [week["load_percent"] for week in result["weeks"]] == [100, 100]


def test_points_out_weeks_that_do_not_fit() -> None:
    result = run(calendar(hours_available_per_week=9))
    assert [week["fits"] for week in result["weeks"]] == [False, False]


def test_leftover_topics_are_returned() -> None:
    result = run(calendar(end="2027-01-04"))
    assert result["unused_topics"] == ["Dois", "Três", "Quatro"]


@pytest.mark.parametrize(
    "changes",
    [
        {"end": "2027-01-03"},
        {"end": "2027-12-31"},
        {"start": "2027-01-06", "end": "2027-01-06"},
        {"start": "amanhã"},
    ],
)
def test_impossible_periods_are_refused(changes: dict[str, str]) -> None:
    with pytest.raises(SkillError):
        run(calendar(**changes))
