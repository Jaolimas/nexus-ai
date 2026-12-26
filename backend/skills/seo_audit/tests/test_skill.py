import json
from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["seo_audit"]


def run(arguments: dict[str, Any], **texts: str) -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": "", **texts})["result"]
    return result


def audit(keyword: str | None = None, **changes: Any) -> dict[str, Any]:
    page = {**json.loads(SKILL.example["texts"]["R1"])["data"], **changes}
    return run({"sources": ["R1"], "keyword": keyword}, R1=json.dumps({"data": page}))


def status(result: dict[str, Any], name: str) -> str:
    return str(next(check["status"] for check in result["checks"] if check["name"] == name))


@pytest.mark.parametrize(
    ("changes", "name", "expected"),
    [
        ({"title": None}, "Título", "problem"),
        ({"title": "x" * 61}, "Título", "warning"),
        ({"title": "x" * 60}, "Título", "ok"),
        ({"headings": []}, "Título principal (H1)", "problem"),
        ({"headings": [{"level": 1, "text": "a"}] * 2}, "Título principal (H1)", "warning"),
        ({"noindex": True}, "Pode ser indexada", "problem"),
        ({"viewport": False}, "Celular", "problem"),
        ({"images_without_alt": 0}, "Imagens com descrição", "ok"),
        ({"words": 10}, "Quantidade de texto", "warning"),
    ],
)
def test_checks(changes: dict[str, Any], name: str, expected: str) -> None:
    assert status(audit(**changes), name) == expected


def test_the_keyword_is_searched_without_accents() -> None:
    result = audit("CAFE ESPECIAL", description="Café especial para quem compra em grãos.")
    assert status(result, "Palavra-chave") == "ok"
    assert status(audit("chá verde"), "Palavra-chave") == "warning"


def test_counts_match_the_list() -> None:
    result = audit(title=None, viewport=False)
    assert result["problems"] == sum(c["status"] == "problem" for c in result["checks"]) == 2


@pytest.mark.parametrize("text", ["não é json", '{"data": []}', "[]", '{"data": {"title": "x"}}'])
def test_another_source_is_refused(text: str) -> None:
    with pytest.raises(SkillError, match="não é a leitura"):
        run({"sources": ["R1"], "keyword": None}, R1=text)
