"""Carrega as skills do repositório. Cada pasta com `metadata.yaml` é uma skill."""

import ast
import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from importlib import import_module
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from backend.ai.ports import ToolSpec
from backend.skills.contracts import SkillContext, SkillModel, SkillOutput, flat_schema

FOLDER = Path(__file__).parent
_LIBRARY = re.compile(r"^from backend\.skills\.library\.(\w+) import", re.MULTILINE)

Category = Literal[
    "data",
    "finance",
    "operations",
    "sales",
    "marketing",
    "governance",
    "communication",
    "technology",
]


class Metadata(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z][a-z_]{2,49}$")
    name: str
    version: int = Field(ge=1)
    category: Category
    owner: str
    description: str
    permissions: list[str]
    # Compara os números da entrada com o texto das fontes. Notas de julgamento não têm fonte.
    check_numbers: bool


@dataclass(frozen=True)
class Skill:
    metadata: Metadata
    instructions: str
    documentation: str
    input: type[SkillModel]
    output: type[SkillOutput]
    run: Callable[[Any, SkillContext], SkillOutput]
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    example: dict[str, Any]
    tests: tuple[str, ...]
    fingerprint: str

    def spec(self) -> ToolSpec:
        description = f"{self.metadata.description} {self.instructions}"
        return ToolSpec(self.metadata.id, " ".join(description.split()), self.input_schema)


def _load(folder: Path) -> Skill:
    metadata = Metadata.model_validate(yaml.safe_load(_read(folder / "metadata.yaml")))
    if metadata.id != folder.name:
        raise ValueError(f"a skill {metadata.id} está na pasta {folder.name}")
    module = import_module(f"backend.skills.{folder.name}.implementation")
    source = _read(folder / "implementation.py")
    parts = [source, _read(folder / "metadata.yaml"), _read(folder / "instructions.md")]
    # Uma mudança no código compartilhado também muda o resultado da skill.
    parts += [_read(FOLDER / "library" / f"{name}.py") for name in sorted(_LIBRARY.findall(source))]
    tests = ast.parse(_read(folder / "tests" / "test_skill.py"))
    return Skill(
        metadata=metadata,
        instructions=_read(folder / "instructions.md").strip(),
        documentation=_read(folder / "SKILL.md"),
        input=module.Input,
        output=module.Output,
        run=module.run,
        input_schema=flat_schema(module.Input, "validation"),
        output_schema=flat_schema(module.Output, "serialization"),
        example=json.loads(_read(folder / "example.json")),
        tests=tuple(
            node.name
            for node in tests.body
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
        ),
        fingerprint=hashlib.sha256("\0".join(parts).encode()).hexdigest(),
    )


def _read(path: Path) -> str:
    # read_text troca CRLF por LF: a impressão digital é a mesma em qualquer sistema.
    return path.read_text(encoding="utf-8")


@lru_cache
def load_skills() -> dict[str, Skill]:
    return {path.parent.name: _load(path.parent) for path in sorted(FOLDER.glob("*/metadata.yaml"))}
