from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["sales_strategy"]


def run(arguments: dict[str, Any], **texts: str) -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": "", **texts})["result"]
    return result


def funnel(*counts: float, target: float = 1000, ticket: float = 100) -> dict[str, Any]:
    stages = [{"name": f"E{index}", "count": count} for index, count in enumerate(counts)]
    return run(
        {
            "sources": ["pedido"],
            "currency": "BRL",
            "stages": stages,
            "revenue_target": target,
            "average_ticket": ticket,
        }
    )


def test_conversions_and_the_weakest_step() -> None:
    result = funnel(200, 100, 20)
    assert [step["percent"] for step in result["conversions"]] == [50, 20]
    assert (result["weakest_step"], result["overall_percent"]) == ("E1 para E2", 10)


def test_the_target_becomes_people_per_stage() -> None:
    result = funnel(200, 100, 20)
    assert [item["needed"] for item in result["needed_by_stage"]] == [100, 50, 10]


def test_a_fraction_of_a_customer_rounds_up() -> None:
    assert funnel(30, 3, target=250)["customers_needed"] == 3
    # Uma conversão com dízima não pode somar uma pessoa a mais.
    assert funnel(30, 3, target=100, ticket=100)["needed_by_stage"][0]["needed"] == 10


@pytest.mark.parametrize("counts", [(10, 20), (10, 0)])
def test_impossible_funnels_are_refused(counts: tuple[int, ...]) -> None:
    with pytest.raises(SkillError):
        funnel(*counts)
