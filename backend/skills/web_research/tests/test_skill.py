from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["web_research"]


def run(arguments: dict[str, Any], **texts: str) -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": "", **texts})["result"]
    return result


def finding(question: int, quote: str, publisher: str, day: str | None) -> dict[str, Any]:
    return {
        "question": question,
        "statement": quote,
        "quote": quote,
        "publisher": publisher,
        "published_on": day,
        "sources": ["R1"],
    }


def research(*findings: dict[str, Any]) -> dict[str, Any]:
    return {
        "reference_date": "2026-12-20",
        "max_age_days": 30,
        "questions": ["Primeira?", "Segunda?"],
        "findings": list(findings),
    }


TEXT = "O consumo de café subiu no ano. A produção de café caiu bastante."


def test_the_same_publisher_does_not_confirm_itself() -> None:
    first = finding(1, "consumo de café subiu", "Jornal A", "2026-12-01")
    again = finding(1, "produção de café caiu", "JORNAL A", "2026-12-01")
    other = finding(1, "produção de café caiu", "Jornal B", "2026-12-01")
    assert run(research(first, again), R1=TEXT)["questions"][0]["coverage"] == "single"
    assert run(research(first, other), R1=TEXT)["questions"][0]["coverage"] == "multiple"


def test_a_quote_that_is_not_in_the_source_answers_nothing() -> None:
    result = run(research(finding(1, "consumo triplicou no ano", "A", None)), R1=TEXT)
    assert result["unanswered"] == ["Primeira?", "Segunda?"]
    assert result["to_review"] == ["consumo triplicou no ano"]


def test_old_and_undated_findings_are_marked() -> None:
    old = finding(1, "consumo de café subiu", "A", "2026-10-01T10:00:00Z")
    undated = finding(2, "produção de café caiu", "B", "ontem")
    findings = run(research(old, undated), R1=TEXT)["findings"]
    assert (findings[0]["age_days"], findings[0]["outdated"]) == (80, True)
    assert findings[1]["outdated"] is None


def test_reads_quotes_inside_a_json_answer() -> None:
    result = run(
        research(finding(1, 'disse "consumo subiu"', "A", None)),
        R1='{"data": [{"text": "Ele disse \\"consumo subiu\\" hoje"}]}',
    )
    assert result["findings"][0]["verified"]


def test_a_question_that_does_not_exist_is_refused() -> None:
    with pytest.raises(SkillError, match="não existe"):
        run(research(finding(3, "consumo de café subiu", "A", None)), R1=TEXT)
