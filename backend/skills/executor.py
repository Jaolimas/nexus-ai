"""Executa uma skill: confere a entrada e as fontes, calcula e confere a saída.

A skill recebe só a entrada e os textos das fontes. Não há banco, rede, arquivo nem segredo ao
alcance dela, e o tamanho da entrada é limitado, o que limita também o tempo.
"""

import json
import logging
from collections.abc import Collection, Iterator, Mapping
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError

from backend.skills.contracts import SkillContext, SkillError
from backend.skills.library.numbers import missing_numbers, numbers_of
from backend.skills.registry import Skill

logger = logging.getLogger(__name__)

_MAX_INPUT = 60_000
_UNVERIFIED = (
    "Há números que não aparecem nas fontes citadas. Este resultado depende de premissas: "
    "classifique o que tirar dele como inference ou hypothesis, nunca como fact."
)


def execute(
    skill: Skill,
    arguments: Any,
    texts: Mapping[str, str],
    premises: Collection[str] = (),
) -> dict[str, Any]:
    """`premises` são as fontes que já dependem de números sem origem conhecida."""
    if len(json.dumps(arguments, ensure_ascii=False, default=str)) > _MAX_INPUT:
        raise SkillError("too_large", "A entrada é grande demais. Envie menos itens ou resuma.")
    try:
        data = skill.input.model_validate(arguments)
    except ValidationError as error:
        raise SkillError("invalid_input", explain(error)) from error
    context = SkillContext(texts)
    values = data.model_dump()
    sources = sorted(set(_cited(values)))
    cited = "\n".join(context.text(source) for source in sources)
    try:
        output = skill.run(data, context)
        result = skill.output.model_validate(output.model_dump()).model_dump(mode="json")
    except SkillError:
        raise
    except Exception as error:
        logger.exception("skill_crashed", extra={"skill": skill.metadata.id})
        raise SkillError("skill_failed", "A skill falhou com esta entrada.") from error
    envelope: dict[str, Any] = {
        "skill": skill.metadata.id,
        "version": skill.metadata.version,
        "sources": sources,
        "executed_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "result": result,
    }
    if skill.metadata.check_numbers:
        missing = missing_numbers(numbers_of(values), cited)
        inherited = [source for source in sources if source in premises]
        if missing or inherited:
            envelope["unverified"] = {
                "numbers": [float(value) for value in missing],
                "from_premises": inherited,
                "note": _UNVERIFIED,
            }
    return envelope


def _cited(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "sources":
                yield from item
            else:
                yield from _cited(item)
    elif isinstance(value, list):
        for item in value:
            yield from _cited(item)


def explain(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in item['loc']) or 'entrada'}: "
        f"{item['msg'].removeprefix('Value error, ')}"
        for item in error.errors()[:5]
    )
