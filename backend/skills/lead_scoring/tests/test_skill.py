from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["lead_scoring"]


def run(arguments: dict[str, Any], text: str = "") -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": text, "R1": text})["result"]
    return result


SOURCES = ["pedido"]


def leads(*scores: list[float | None]) -> dict[str, Any]:
    return {
        "sources": SOURCES,
        "criteria": [
            {"name": "Orçamento", "weight": 3},
            {"name": "Urgência", "weight": 2},
            {"name": "Perfil", "weight": 1},
        ],
        "leads": [{"name": f"L{i}", "scores": s} for i, s in enumerate(scores)],
    }


def test_weights_the_scores() -> None:
    lead = run(leads([8, 9, 7]))["leads"][0]
    # (8 x 3 + 9 x 2 + 7) / 6 = 8,1667
    assert (lead["score"], lead["tier"]) == (81.7, "hot")
    assert (lead["strongest"], lead["weakest"]) == ("Urgência", "Perfil")


def test_unknown_is_neither_zero_nor_an_advantage() -> None:
    result = run(leads([None, None, 10], [5, 5, 5], [None, None, None]))["leads"]
    assert [(lead["name"], lead["tier"]) for lead in result] == [
        ("L1", "warm"),
        ("L0", "unknown"),
        ("L2", "unknown"),
    ]
    assert result[1]["missing"] == ["Orçamento", "Urgência"]
    assert [lead["position"] for lead in result] == [1, 2, 3]


@pytest.mark.parametrize("scores", [[1, 2], [11, 1, 1], [-1, 1, 1]])
def test_invalid_scores_are_refused(scores: list[float | None]) -> None:
    with pytest.raises(SkillError):
        run(leads(scores))
