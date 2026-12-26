from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["copywriting"]


def run(arguments: dict[str, Any], **texts: str) -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": "", **texts})["result"]
    return result


def check(text: str, channel: str = "instagram_caption", **changes: Any) -> dict[str, Any]:
    arguments = {
        "sources": ["pedido"],
        "required_terms": [],
        "forbidden_terms": [],
        "pieces": [{"name": "Peça", "channel": channel, "text": text}],
        **changes,
    }
    result: dict[str, Any] = run(arguments, pedido="Frete de R$ 9 e 20 cafés.")["pieces"][0]
    return result


def test_the_limit_depends_on_the_channel() -> None:
    assert check("x" * 30, "google_ads_headline")["ready"]
    assert not check("x" * 31, "google_ads_headline")["fits"]
    assert check("x" * 4000, "landing_page")["limit"] is None


def test_a_number_without_source_blocks_the_text() -> None:
    assert check("Frete de R$ 9")["ready"]
    piece = check("Mais de 5000 clientes")
    assert (piece["numbers_without_source"], piece["ready"]) == ([5000], False)


@pytest.mark.parametrize("text", ["Resultado garantido", "O melhor da cidade", "Compra sem risco"])
def test_absolute_promises_need_proof(text: str) -> None:
    piece = check(text)
    assert piece["claims_to_prove"]
    assert not piece["ready"]


def test_forbidden_blocks_and_missing_only_informs() -> None:
    assert not check("Café barato", forbidden_terms=["BARATO"])["ready"]
    piece = check("Café fresco", required_terms=["entrega"])
    assert (piece["missing_terms"], piece["ready"]) == (["entrega"], True)


def test_empty_text_is_refused() -> None:
    with pytest.raises(SkillError):
        check("  ")
