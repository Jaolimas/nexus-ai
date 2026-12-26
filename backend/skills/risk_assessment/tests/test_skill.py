from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["risk_assessment"]


def run(arguments: dict[str, Any], text: str = "") -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": text, "R1": text})["result"]
    return result


SOURCES = ["pedido"]


def risks(*items: tuple[int, int, str | None, int, int]) -> dict[str, Any]:
    fields = ("probability", "impact", "mitigation", "residual_probability", "residual_impact")
    rows = [
        {"description": f"R{i}", **dict(zip(fields, item, strict=True))}
        for i, item in enumerate(items)
    ]
    return {"sources": SOURCES, "risks": rows}


@pytest.mark.parametrize(
    ("probability", "impact", "level"),
    [
        (5, 4, "critical"),
        (4, 4, "high"),
        (3, 4, "high"),
        (1, 5, "high"),
        (5, 1, "medium"),
        (2, 2, "low"),
    ],
)
def test_levels(probability: int, impact: int, level: str) -> None:
    result = run(risks((probability, impact, None, probability, impact)))
    assert (result["risks"][0]["level"], result[level]) == (level, 1)


def test_improvement_without_mitigation_is_ignored() -> None:
    result = run(risks((5, 5, "  ", 1, 1)))
    assert result["risks"][0]["residual_score"] == 25
    assert result["needs_human_decision"] == result["without_mitigation"] == ["R0"]
    assert any("nota foi mantida" in note for note in result["notes"])


def test_a_mitigated_risk_leaves_the_decision_list() -> None:
    result = run(risks((2, 2, None, 2, 2), (4, 5, "Plano B", 2, 3)))
    assert [risk["description"] for risk in result["risks"]] == ["R1", "R0"]
    assert result["needs_human_decision"] == []


@pytest.mark.parametrize("grade", [0, 6])
def test_grades_go_from_one_to_five(grade: int) -> None:
    with pytest.raises(SkillError):
        run(risks((grade, 1, None, 1, 1)))
