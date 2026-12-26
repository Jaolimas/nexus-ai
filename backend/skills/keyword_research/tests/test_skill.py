from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["keyword_research"]


def run(arguments: dict[str, Any], **texts: str) -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": "", **texts})["result"]
    return result


def term(name: str, relevance: int = 5, **changes: Any) -> dict[str, Any]:
    return {
        "term": name,
        "intent": "informational",
        "relevance": relevance,
        "monthly_searches": None,
        "difficulty": None,
        **changes,
    }


def rank(*terms: dict[str, Any]) -> dict[str, Any]:
    return run({"sources": ["pedido"], "keywords": list(terms)})


def test_difficulty_lowers_the_priority() -> None:
    result = rank(term("a", 9, difficulty=80), term("b", 6))
    assert [(item["term"], item["priority"]) for item in result["keywords"]] == [
        ("b", 60),
        ("a", 50),
    ]


def test_searches_only_break_ties() -> None:
    result = rank(term("a", monthly_searches=10), term("b", monthly_searches=90), term("c", 6))
    assert [item["term"] for item in result["keywords"]] == ["c", "b", "a"]
    assert result["without_volume"] == 1


def test_repeated_terms_ignore_accents_and_case() -> None:
    result = rank(term("Café"), term("cafe"))
    assert (len(result["keywords"]), result["duplicates"]) == (1, ["cafe"])


def test_groups_start_with_who_wants_to_buy() -> None:
    result = rank(term("como fazer"), term("comprar", intent="transactional"))
    assert [group["intent"] for group in result["groups"]] == ["transactional", "informational"]


def test_impossible_difficulty_is_refused() -> None:
    with pytest.raises(SkillError, match="0 a 100"):
        rank(term("a", difficulty=101))
