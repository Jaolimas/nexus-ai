import ast
import json
import subprocess
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from backend.agents.contracts import BRIEF
from backend.agents.definition import load_registry
from backend.agents.tools import TOOLS
from backend.ai.claude_code_provider import _arguments
from backend.ai.ports import ModelRequest, UserMessage
from backend.organization.catalog import load_catalog
from backend.skills.build import read_lock, schemas
from backend.skills.contracts import SkillError, rounded
from backend.skills.executor import execute
from backend.skills.library.numbers import missing_numbers, unsupported_numbers
from backend.skills.registry import FOLDER, Skill, load_skills

SKILLS = load_skills()
each_skill = pytest.mark.parametrize("skill", SKILLS.values(), ids=SKILLS)
# Cálculo e texto. Nada que alcance disco, rede, processos, banco ou configuração.
_ALLOWED = {
    # `ast` e `json` só leem texto; quem executaria código é `compile`, recusado abaixo.
    *("ast", "json", "pydantic"),
    *("collections", "dataclasses", "datetime", "decimal", "math", "re", "statistics"),
    *("typing", "unicodedata", "backend.skills.contracts", "backend.skills.library"),
}


def _budget(actual: float, source: str = "pedido") -> dict[str, Any]:
    line = {"category": "Café", "kind": "expense", "planned": 100, "actual": actual}
    return {"sources": [source], "currency": "BRL", "tolerance_percent": 10, "lines": [line]}


def test_the_thirty_skills_are_ready() -> None:
    assert len(SKILLS) == 30
    assert not set(SKILLS) & set(TOOLS)
    assert {skill.metadata.owner for skill in SKILLS.values()} <= {
        agent.code for agent in load_catalog().agents
    }


@each_skill
def test_every_skill_is_complete_and_its_example_works(skill: Skill) -> None:
    assert len(skill.tests) >= 3
    for heading in ("Finalidade", "Entradas", "Processo", "Saída", "Restrições"):
        assert f"\n## {heading}\n" in skill.documentation
    # As instruções acompanham cada pergunta ao modelo e custam a cada volta.
    assert len(skill.spec().description) < 400
    assert skill.example["texts"]["pedido"].startswith("Demonstração.")
    result = execute(skill, skill.example["arguments"], skill.example["texts"])
    assert "unverified" not in result
    assert json.dumps(result, allow_nan=False)


@each_skill
def test_published_files_match_the_code(skill: Skill) -> None:
    code, version = skill.metadata.id, str(skill.metadata.version)
    assert read_lock()[code][version] == skill.fingerprint, "aumente a versão e rode o build"
    for name, content in schemas(skill).items():
        assert (FOLDER / code / "schemas" / f"{name}.json").read_text("utf-8") == content


@pytest.mark.parametrize(
    "path",
    [*FOLDER.glob("*/implementation.py"), *FOLDER.glob("library/*.py")],
    ids=lambda path: f"{path.parent.name}/{path.stem}",
)
def test_skills_have_no_way_out(path: Path) -> None:
    tree = ast.parse(path.read_text("utf-8"))
    imported = {
        name
        for node in ast.walk(tree)
        for name in (
            [alias.name for alias in node.names]
            if isinstance(node, ast.Import)
            else [str(node.module)]
            if isinstance(node, ast.ImportFrom)
            else []
        )
    }
    assert all(
        any(name == allowed or name.startswith(f"{allowed}.") for allowed in _ALLOWED)
        for name in imported
    ), imported
    called = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not called & {"open", "eval", "exec", "compile", "__import__", "getenv"}


def test_invalid_input_gives_typed_and_readable_errors() -> None:
    skill = SKILLS["budget_analysis"]
    cases: list[tuple[Any, str]] = [
        ({}, "invalid_input"),
        ([], "invalid_input"),
        (_budget(float("nan")), "invalid_input"),
        (_budget(1e30), "invalid_input"),
        ({**_budget(1), "extra": 1}, "invalid_input"),
        (_budget(1, source="R9"), "unknown_source"),
        ({**_budget(1), "currency": "x" * 70_000}, "too_large"),
    ]
    for arguments, code in cases:
        with pytest.raises(SkillError) as error:
            execute(skill, arguments, {"pedido": ""})
        assert error.value.code == code, arguments
    with pytest.raises(SkillError, match=r"lines.0.actual: use um valor maior ou igual a zero"):
        execute(skill, _budget(-1), {"pedido": ""})


def test_numbers_without_a_source_are_flagged_and_stay_flagged() -> None:
    skill = SKILLS["budget_analysis"]
    text = "Planejei 100 e gastei 130, com tolerância de 10%."
    assert "unverified" not in execute(skill, _budget(130), {"pedido": text})
    flagged = execute(skill, _budget(999), {"pedido": text})
    assert flagged["unverified"]["numbers"] == [999]
    # O resultado de uma premissa traz o número, mas citá-lo não apaga a origem.
    texts = {"R1": json.dumps(flagged)}
    second = execute(skill, _budget(999, source="R1"), texts, premises={"R1"})
    assert second["unverified"]["from_premises"] == ["R1"]


@pytest.mark.parametrize(
    ("value", "text", "found"),
    [
        ("1200", "R$ 1.200", True),
        ("1200.5", "R$ 1.200,50", True),
        ("1200.5", "US$ 1,200.50", True),
        ("2000", "2 mil reais", True),
        ("1500000", "1,5 milhão", True),
        ("2000000000", "2 bilhões", True),
        ("0.05", "cresceu 5%", True),
        ("-40", "queda de 40", True),
        ("5", "são 500", False),
        ("12", "em 2012", False),
        ("0", "nada", True),
    ],
)
def test_numbers_are_found_as_people_write_them(value: str, text: str, found: bool) -> None:
    assert (missing_numbers([Decimal(value)], text) == []) is found


def test_a_statement_needs_only_one_reading_of_each_number() -> None:
    assert unsupported_numbers("São 1.200 por 2 mil", "1200 e 2000") == []
    assert unsupported_numbers("São 1.300", "1200") == [Decimal(1300)]


def test_half_cents_round_up() -> None:
    assert (rounded(Decimal("0.625")), rounded(Decimal("-0.625"))) == (
        Decimal("0.63"),
        Decimal("-0.63"),
    )


@pytest.mark.parametrize("code", load_registry())
def test_the_request_fits_the_windows_command_line(code: str) -> None:
    definition = load_registry()[code]
    tools = [TOOLS[name].spec(name) for name in definition.tools]
    tools += [SKILLS[name].spec() for name in definition.skills]
    instructions = definition.instructions(
        name="Agente", mission="m" * 500, department="Departamento"
    )
    request = ModelRequest(
        model="claude-opus-5-6",
        instructions=instructions,
        messages=[UserMessage("Olá")],
        tools=tools,
        allow_tools=True,
        output_schema=BRIEF.schema,
        effort="medium",
        max_output_tokens=8000,
        timeout_seconds=60,
    )
    # O Windows aceita 32767 caracteres. A folga é para o caminho do programa.
    assert len(subprocess.list2cmdline(_arguments(request))) < 30_000
