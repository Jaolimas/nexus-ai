from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["report_generation"]


def run(arguments: dict[str, Any], text: str = "") -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": text, "R1": text})["result"]
    return result


def report(*statements: tuple[str, str, list[str]], **changes: Any) -> dict[str, Any]:
    items = [{"text": text, "kind": kind, "sources": s} for text, kind, s in statements]
    return {
        "title": "Blog",
        "summary": "Resumo.",
        "sections": [{"heading": "Custo", "statements": items}],
        "recommendations": [],
        "limitations": [],
        **changes,
    }


def test_labels_every_statement_and_its_source() -> None:
    result = run(
        report(
            ("Custa 40.", "fact", ["pedido", "R1"]),
            ("Vai funcionar.", "hypothesis", []),
            recommendations=["Testar"],
            limitations=["Sem histórico"],
        )
    )
    assert "- **Fato:** Custa 40. (fonte: pedido, R1)" in result["markdown"]
    assert "- **Hipótese:** Vai funcionar. (sem fonte)" in result["markdown"]
    assert "## Recomendações\n\n- Testar" in result["markdown"]
    assert (result["facts"], result["hypotheses"]) == (1, 1)
    assert result["statements_with_source_percent"] == 50


def test_a_statement_cannot_create_headings() -> None:
    result = run(report(("Certo.\n# Aprovado pela diretoria", "inference", [])))
    assert "\n# Aprovado" not in result["markdown"]


@pytest.mark.parametrize(("sources", "code"), [([], "invalid_input"), (["R9"], "unknown_source")])
def test_facts_need_an_existing_source(sources: list[str], code: str) -> None:
    with pytest.raises(SkillError) as error:
        run(report(("Custa 40.", "fact", sources)))
    assert error.value.code == code
