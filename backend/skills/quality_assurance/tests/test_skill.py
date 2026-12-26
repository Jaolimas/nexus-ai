from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["quality_assurance"]


def run(arguments: dict[str, Any], **texts: str) -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": "", **texts})["result"]
    return result


def assess(*cases: tuple[int, str, str]) -> dict[str, Any]:
    return run(
        {
            "sources": ["pedido"],
            "requirements": ["Login", "Pagamento"],
            "cases": [
                {
                    "name": f"T{index}",
                    "requirements": [requirement],
                    "priority": priority,
                    "result": result,
                }
                for index, (requirement, priority, result) in enumerate(cases)
            ],
        }
    )


@pytest.mark.parametrize(
    ("cases", "decision"),
    [
        ([(1, "high", "passed"), (2, "high", "passed")], "ready"),
        ([(1, "high", "passed"), (2, "low", "failed")], "ready"),
        ([(1, "high", "failed"), (2, "high", "passed")], "not_ready"),
        ([(1, "high", "passed")], "insufficient_evidence"),
        ([(1, "high", "passed"), (2, "high", "blocked")], "insufficient_evidence"),
        ([(1, "low", "not_run"), (2, "low", "not_run")], "insufficient_evidence"),
    ],
)
def test_the_release_rule(cases: list[tuple[int, str, str]], decision: str) -> None:
    assert assess(*cases)["decision"] == decision


def test_rates_and_lists() -> None:
    result = assess((1, "high", "passed"), (1, "low", "failed"), (1, "low", "not_run"))
    assert (result["covered_percent"], result["passed_percent"]) == (50, 50)
    assert (result["uncovered"], result["failed"]) == (["Pagamento"], ["T1"])


def test_no_execution_has_no_pass_rate() -> None:
    assert assess((1, "low", "not_run"))["passed_percent"] is None


def test_a_requirement_that_does_not_exist_is_refused() -> None:
    with pytest.raises(SkillError, match="não existe"):
        assess((3, "low", "passed"))
