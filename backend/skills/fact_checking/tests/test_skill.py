from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["fact_checking"]


def run(arguments: dict[str, Any], text: str = "") -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": text, "R1": text})["result"]
    return result


TEXT = "O plano custa US$ 1.200,50 por ano, segundo a “Tabela Única”. Há 47 cargos previstos."


def verdict(statement: str, quote: str | None, source: str = "R1") -> dict[str, Any]:
    claim = {"statement": statement, "quote": quote, "sources": [source]}
    result: dict[str, Any] = run({"claims": [claim]}, TEXT)["claims"][0]
    return result


@pytest.mark.parametrize(
    ("statement", "quote", "expected"),
    [
        ("São 47 cargos.", "Há 47 cargos previstos", "supported"),
        ("Custa 1200,50 dólares.", "custa US$ 1.200,50 por ANO", "supported"),
        ("Segue a tabela única.", 'segundo a "tabela unica"', "supported"),
        ("Custa 1200,50 dólares.", 'segundo a "tabela unica"', "numbers_not_found"),
        ("São 48 cargos.", "Há 47 cargos previstos", "numbers_not_found"),
        ("São 47 cargos.", "Há 47 cargos ocupados", "quote_not_found"),
        ("São 47 cargos.", "cargos", "no_quote"),
        ("São 47 cargos.", None, "no_quote"),
    ],
)
def test_verdicts(statement: str, quote: str | None, expected: str) -> None:
    assert verdict(statement, quote)["verdict"] == expected


def test_the_number_must_be_where_the_quote_is() -> None:
    claim = {
        "statement": "O contrato tem 12 meses.",
        "quote": "contrato assinado",
        "sources": ["R1", "R2"],
    }
    texts = {"R1": "O contrato assinado ontem.", "R2": "Temos 12 clientes."}
    result = execute(SKILL, {"claims": [claim]}, texts)["result"]
    assert result["claims"][0]["verdict"] == "numbers_not_found"
    assert (result["supported_percent"], len(result["to_review"])) == (0, 1)


def test_a_claim_does_not_confirm_itself() -> None:
    # Achado na avaliação com o modelo real: o 10 estava no pedido, dentro da própria pergunta.
    text = 'Confira com "o aviso é de 30 dias": dá para cancelar com 10 dias?'
    claim = {
        "statement": "Dá para cancelar com 10 dias.",
        "quote": "o aviso é de 30 dias",
        "sources": ["pedido"],
    }
    assert run({"claims": [claim]}, text)["claims"][0]["verdict"] == "numbers_not_found"


def test_unknown_sources_are_refused() -> None:
    with pytest.raises(SkillError, match="R9 não existe"):
        verdict("São 47 cargos.", "Há 47 cargos previstos", "R9")
