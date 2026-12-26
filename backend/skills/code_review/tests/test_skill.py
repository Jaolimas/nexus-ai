from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["code_review"]


def run(arguments: dict[str, Any], **texts: str) -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": "", **texts})["result"]
    return result


def review(code: str, language: str = "python") -> dict[str, Any]:
    return run({"sources": ["pedido"], "file": "a", "language": language, "code": code})


@pytest.mark.parametrize(
    ("code", "language", "severity"),
    [
        ('api_key = "abcdef123456"', "python", "high"),
        ("eval(texto)", "python", "high"),
        ("subprocess.run(x, shell=True)", "python", "high"),
        ('db.execute(f"SELECT * FROM t WHERE id={x}")', "python", "high"),
        ("db.query(`SELECT * FROM t WHERE id=${id}`)", "typescript", "high"),
        ("requests.get(url, verify=False)", "python", "high"),
        ("no.innerHTML = texto", "javascript", "medium"),
        ("def f(a=[]):\n    return a", "python", "medium"),
        ("try:\n    x()\nexcept ValueError:\n    pass", "python", "medium"),
        ("const a: any = 1", "typescript", "low"),
    ],
)
def test_known_problems(code: str, language: str, severity: str) -> None:
    assert severity in {item["severity"] for item in review(code, language)["findings"]}


def test_safe_code_has_no_findings() -> None:
    code = 'def f(a: int) -> int:\n    db.execute("SELECT 1 WHERE id = %s", (a,))\n    return a'
    result = review(code)
    assert (result["findings"], result["parsed"]) == ([], True)


def test_the_secret_is_not_repeated() -> None:
    assert "abcdef123456" not in str(review('api_key = "abcdef123456"'))


def test_broken_python_is_reported_with_its_line() -> None:
    result = review("x = 1\ndef f(:")
    assert (result["parsed"], result["findings"][0]["line"]) == (False, 2)


def test_code_that_is_not_in_the_source_is_flagged() -> None:
    assert any("não é cópia" in note for note in review("x = 1")["notes"])


def test_too_much_code_is_refused() -> None:
    with pytest.raises(SkillError):
        review("x" * 40_001)
