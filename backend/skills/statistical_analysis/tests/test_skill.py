from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["statistical_analysis"]


def run(arguments: dict[str, Any], text: str = "") -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": text, "R1": text})["result"]
    return result


SOURCES = ["pedido"]


def study(*samples: list[float], test: str = "none", confidence: int = 95) -> dict[str, Any]:
    named = [{"name": f"S{i}", "values": values} for i, values in enumerate(samples)]
    return {
        "sources": SOURCES,
        "samples": named,
        "test": test,
        "confidence_percent": confidence,
    }


def test_describes_a_sample_with_its_confidence_interval() -> None:
    sample = run(study([2, 4, 4, 4, 5, 5, 7, 9]))["samples"][0]
    assert (sample["mean"], sample["standard_deviation"]) == (5, 2.1381)
    # t(0,975; 7) = 2,3646, da tabela da distribuição.
    assert (sample["mean_low"], sample["mean_high"]) == (3.2125, 6.7875)


def test_finds_outliers() -> None:
    assert run(study([10, 11, 12, 11, 10, 95]))["samples"][0]["outliers"] == [95]


def test_welch_difference_matches_the_published_example() -> None:
    # Dados de sono de Student (1908): t = -1,8608, gl = 17,776, p = 0,0794.
    first = [0.7, -1.6, -0.2, -1.2, -0.1, 3.4, 3.7, 0.8, 0.0, 2.0]
    second = [1.9, 0.8, 1.1, 0.1, -0.1, 4.4, 5.5, 1.6, 4.6, 3.4]
    test = run(study(first, second, test="difference"))["test"]
    assert (test["estimate"], test["p_value"]) == (-1.58, 0.0794)
    assert (test["low"], test["high"]) == (-3.3655, 0.2055)
    assert test["significant"] is False
    assert run(study(first, second, test="difference", confidence=90))["test"]["significant"]


def test_correlation_never_reports_a_zero_probability() -> None:
    test = run(study([1, 2, 3, 4, 5], [2, 4, 6, 8, 10], test="correlation"))["test"]
    assert (test["estimate"], test["p_value"], test["significant"]) == (1, 0.0001, True)


@pytest.mark.parametrize(
    ("arguments", "code"),
    [
        (study([1, 2], test="difference"), "invalid_input"),
        (study([1, 2, 3, 4], [1, 2, 3], test="correlation"), "invalid_input"),
        (study([1, 2, 3], [1, 2, 3], test="correlation"), "insufficient_data"),
        (study([1, 1, 1, 1], [1, 2, 3, 4], test="correlation"), "insufficient_data"),
        (study([2, 2], [2, 2], test="difference"), "insufficient_data"),
        (study([1]), "invalid_input"),
    ],
)
def test_impossible_tests_are_refused(arguments: dict[str, Any], code: str) -> None:
    with pytest.raises(SkillError) as error:
        run(arguments)
    assert error.value.code == code
