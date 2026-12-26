import json
from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["contract_review"]


def run(arguments: dict[str, Any], **texts: str) -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": "", **texts})["result"]
    return result


CONTRACT = SKILL.example["texts"]["R1"]


def review(text: str) -> dict[str, Any]:
    return run({"sources": ["R1"]}, R1=text)


def test_finds_what_is_there_and_lists_what_is_not() -> None:
    result = review(CONTRACT)
    found = {item["topic"] for item in result["found"]}
    assert {"Objeto", "Rescisão", "Multa", "Foro"} <= found
    assert "Confidencialidade" in result["missing"]
    assert not found & set(result["missing"])


def test_alerts_quote_the_contract() -> None:
    alerts = {item["why"]: item["excerpt"] for item in review(CONTRACT)["alerts"]}
    assert "multa de 30%" in alerts["Multa de 20% ou mais."]
    assert any("Renova sozinho" in why for why in alerts)


def test_a_small_fine_is_not_an_alert() -> None:
    result = review(CONTRACT.replace("30%", "2%"))
    assert not any("Multa" in item["why"] for item in result["alerts"])


def test_reads_a_document_returned_as_json() -> None:
    assert review(json.dumps({"passages": [{"text": CONTRACT}]}))["found"]


def test_too_little_text_is_refused() -> None:
    with pytest.raises(SkillError, match="pouco texto"):
        review("Contrato.")
