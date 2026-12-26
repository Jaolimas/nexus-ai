from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["document_analysis"]


def run(arguments: dict[str, Any], text: str = "") -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": text, "R1": text})["result"]
    return result


CONTRACT = """Contrato com a Exemplo Ltda., CNPJ 11.222.333/0001-81 (e não 11.222.333/0001-82).
Assinado em 1º de março de 2027, por R$ 1.500,00 ao mês. O atraso gera multa de 2%.
A vigência vai até 28/02/2028. A data 31/02/2027 não existe.
Contato: ana@exemplo.test, https://exemplo.test/contrato. CPF 529.982.247-25."""


def read(*terms: str, text: str = CONTRACT) -> dict[str, Any]:
    document: dict[str, Any] = run({"sources": ["R1"], "terms": list(terms)}, text)["documents"][0]
    return document


def test_extracts_what_the_text_brings() -> None:
    document = read()
    assert document["dates"] == ["2027-03-01", "2028-02-28"]
    assert document["amounts"] == ["R$ 1.500,00"]
    assert document["percentages"] == ["2%"]
    assert document["companies"] == ["11.222.333/0001-81"]
    assert document["emails"] == ["ana@exemplo.test"]
    assert document["links"] == ["https://exemplo.test/contrato"]


def test_personal_ids_are_counted_and_never_repeated() -> None:
    document = read()
    assert document["personal_ids"] == 1
    assert "529.982" not in str({**document, "terms": []})


def test_finds_terms_and_says_what_is_missing() -> None:
    result = run({"sources": ["R1"], "terms": ["Multa", "garantia"]}, CONTRACT)
    found, missing = result["documents"][0]["terms"]
    assert (found["occurrences"], found["excerpts"]) == (1, ["O atraso gera multa de 2%."])
    assert missing["occurrences"] == 0
    assert any("não menciona: garantia" in note for note in result["notes"])


def test_separates_commitments() -> None:
    commitments = read()["commitments"]
    assert "A vigência vai até 28/02/2028." in commitments
    assert not any("Contato" in phrase for phrase in commitments)


@pytest.mark.parametrize("text", ["1" * 200_000, "a." * 100_000, "R$ " + "1." * 90_000, "@" * 9999])
def test_hostile_texts_do_not_stall_the_reading(text: str) -> None:
    assert read(text=text)["dates"] == []


def test_unknown_sources_are_refused() -> None:
    with pytest.raises(SkillError) as error:
        run({"sources": ["R9"], "terms": []})
    assert error.value.code == "unknown_source"
