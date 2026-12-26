from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["budget_analysis"]


def run(arguments: dict[str, Any], text: str = "") -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": text, "R1": text})["result"]
    return result


SOURCES = ["pedido"]


def budget(*lines: tuple[str, str, float, float]) -> dict[str, Any]:
    fields = ("category", "kind", "planned", "actual")
    return {
        "sources": SOURCES,
        "currency": "BRL",
        "tolerance_percent": 10,
        "lines": [dict(zip(fields, line, strict=True)) for line in lines],
    }


@pytest.mark.parametrize(
    ("kind", "planned", "actual", "status"),
    [
        ("expense", 100, 110, "within_tolerance"),
        ("expense", 100, 110.01, "unfavorable"),
        ("expense", 100, 50, "favorable"),
        ("revenue", 100, 50, "unfavorable"),
        ("revenue", 100, 150, "favorable"),
        ("expense", 0, 5, "unplanned"),
        ("revenue", 0, 5, "favorable"),
        ("expense", 0, 0, "within_tolerance"),
    ],
)
def test_reads_the_deviation_by_kind(kind: str, planned: float, actual: float, status: str) -> None:
    assert run(budget(("x", kind, planned, actual)))["lines"][0]["status"] == status


def test_totals_and_attention_follow_the_money() -> None:
    result = run(
        budget(
            ("Café", "expense", 10, 30),
            ("Anúncios", "expense", 1000, 1500),
            ("Vendas", "revenue", 3000, 3000),
        )
    )
    assert result["needs_attention"] == ["Anúncios", "Café"]
    assert (result["planned_result"], result["actual_result"]) == (1990, 1470)
    assert result["lines"][0]["variance_percent"] == 200


def test_repeated_categories_are_refused() -> None:
    with pytest.raises(SkillError, match="repetidas"):
        run(budget(("Café", "expense", 1, 1), ("café", "expense", 1, 1)))
