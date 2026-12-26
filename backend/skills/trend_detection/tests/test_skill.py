from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["trend_detection"]


def run(arguments: dict[str, Any], **texts: str) -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": "", **texts})["result"]
    return result


def detect(minimum: int = 0, **topics: list[float]) -> dict[str, Any]:
    return run(
        {
            "sources": ["pedido"],
            "threshold_percent": 20,
            "minimum_total": minimum,
            "topics": [{"name": name, "values": values} for name, values in topics.items()],
        }
    )


@pytest.mark.parametrize(
    ("values", "direction", "change"),
    [
        ([10, 10, 12, 12], "rising", 20),
        ([10, 10, 11, 11], "stable", 10),
        ([10, 10, 8, 8], "falling", -20),
        ([0, 0, 5, 5], "new", None),
        ([0, 0, 0, 0], "unclear", None),
    ],
)
def test_direction(values: list[float], direction: str, change: float | None) -> None:
    topic = detect(x=values)["topics"][0]
    assert (topic["direction"], topic["change_percent"]) == (direction, change)


def test_low_volume_is_not_a_trend() -> None:
    assert detect(minimum=50, x=[1, 1, 5, 5])["topics"][0]["direction"] == "unclear"


def test_the_middle_period_is_left_out_of_odd_series() -> None:
    topic = detect(x=[10, 10, 999, 20, 20])["topics"][0]
    assert (topic["earlier_average"], topic["recent_average"]) == (10, 20)


def test_topics_need_the_same_periods() -> None:
    with pytest.raises(SkillError, match="mesmos períodos"):
        detect(a=[1, 2, 3, 4], b=[1, 2, 3, 4, 5])
