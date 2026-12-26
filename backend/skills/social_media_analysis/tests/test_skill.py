from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["social_media_analysis"]


def run(arguments: dict[str, Any], **texts: str) -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": "", **texts})["result"]
    return result


def post(name: str, reach: float, likes: float, kind: str = "foto", day: str = "2026-12-01") -> Any:
    return {
        "name": name,
        "format": kind,
        "published_on": day,
        "reach": reach,
        "likes": likes,
        "comments": 0,
        "shares": 0,
        "saves": 0,
    }


def analyse(*posts: Any) -> dict[str, Any]:
    return run({"sources": ["pedido"], "posts": list(posts)})


def test_the_general_rate_weighs_the_reach() -> None:
    result = analyse(post("A", 1000, 10), post("B", 100, 10))
    assert result["engagement_percent"] == 1.82
    assert (result["best"]["name"], result["worst"]["name"]) == ("B", "A")


def test_small_groups_come_last_and_marked() -> None:
    photos = [post(str(index), 100, 1) for index in range(3)]
    groups = analyse(*photos, post("V", 100, 90, "Vídeo"))["by_format"]
    assert [(group["name"], group["enough"]) for group in groups] == [
        ("foto", True),
        ("vídeo", False),
    ]


def test_groups_by_weekday() -> None:
    result = analyse(post("A", 1, 0), post("B", 1, 0, day="2026-12-06"))
    assert {group["name"] for group in result["by_weekday"]} == {"terça", "domingo"}


def test_bad_dates_and_missing_reach_are_refused() -> None:
    with pytest.raises(SkillError, match="AAAA-MM-DD"):
        analyse(post("A", 1, 1), post("B", 1, 1, day="01/12/2026"))
    with pytest.raises(SkillError, match="alcance"):
        analyse(post("A", 1, 1), post("B", 0, 1))
