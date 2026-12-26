"""O que toda skill usa para declarar entrada, saída e erros.

Os schemas de entrada vão para o modelo, que só aceita um subconjunto do JSON Schema: todo campo é
obrigatório e os limites ficam em validadores, fora do schema.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, PlainSerializer, WithJsonSchema

_LARGEST = Decimal(10) ** 15


def _bounded(value: Decimal) -> Decimal:
    if abs(value) > _LARGEST:
        raise ValueError("o número é grande demais")
    return value


def _not_negative(value: Decimal) -> Decimal:
    if value < 0:
        raise ValueError("use um valor maior ou igual a zero")
    return value


def _positive(value: Decimal) -> Decimal:
    if value <= 0:
        raise ValueError("use um valor maior que zero")
    return value


def _short(value: str) -> str:
    value = value.strip()
    if not 1 <= len(value) <= 500:
        raise ValueError("escreva de 1 a 500 caracteres")
    return value


Number = Annotated[
    Decimal,
    WithJsonSchema({"type": "number"}),
    AfterValidator(_bounded),
    PlainSerializer(float, return_type=float, when_used="json"),
]
Amount = Annotated[Number, AfterValidator(_not_negative)]
Positive = Annotated[Number, AfterValidator(_positive)]
Text = Annotated[str, AfterValidator(_short)]


def size(smallest: int, largest: int) -> AfterValidator:
    def check(items: Sequence[Any]) -> Sequence[Any]:
        if not smallest <= len(items) <= largest:
            raise ValueError(f"envie de {smallest} a {largest} itens")
        return items

    return AfterValidator(check)


def between(smallest: int, largest: int) -> AfterValidator:
    def check(value: Any) -> Any:
        if not smallest <= value <= largest:
            raise ValueError(f"use um valor de {smallest} a {largest}")
        return value

    return AfterValidator(check)


Sources = Annotated[list[Text], size(1, 20)]


class SkillModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SkillOutput(SkillModel):
    # Avisos sobre o que o resultado não garante. A skill os produz; o agente deve repassá-los.
    notes: list[str]


@dataclass(frozen=True)
class SkillContext:
    """Tudo o que uma skill enxerga além da entrada: o texto das fontes já consultadas."""

    texts: Mapping[str, str] = field(default_factory=dict)

    def text(self, source: str) -> str:
        if source not in self.texts:
            raise SkillError("unknown_source", f"A fonte {source} não existe nesta tarefa.")
        return self.texts[source]


ErrorCode = Literal[
    "invalid_input", "unknown_source", "insufficient_data", "too_large", "skill_failed"
]


class SkillError(Exception):
    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def rounded(value: Decimal | float, places: int = 2) -> Decimal:
    # Meio centavo sobe, como em qualquer recibo; `round` iria para o par mais próximo.
    return Decimal(value).quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)


def percent(part: Decimal, whole: Decimal) -> Decimal | None:
    """Nulo quando não há base de comparação; zero diria outra coisa."""
    return rounded(part / whole * 100) if whole else None


def flat_schema(model: type[BaseModel], mode: Literal["validation", "serialization"]) -> Any:
    """Schema sem `$defs`: ele é encaixado dentro de outro, onde as referências se perderiam."""
    schema = model.model_json_schema(mode=mode)
    definitions = schema.pop("$defs", {})

    def inline(node: Any) -> Any:
        if isinstance(node, list):
            return [inline(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return inline(definitions[node["$ref"].rsplit("/", 1)[1]])
        return {
            # Só o rótulo automático é descartado; um campo pode se chamar "title".
            key: {name: inline(item) for name, item in value.items()}
            if key == "properties"
            else inline(value)
            for key, value in node.items()
            if key not in ("title", "description")
        }

    return inline(schema)
