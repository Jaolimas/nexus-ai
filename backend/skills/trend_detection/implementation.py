from decimal import Decimal
from typing import Annotated, Literal

from backend.skills.contracts import (
    Amount,
    Number,
    SkillContext,
    SkillError,
    SkillModel,
    SkillOutput,
    Sources,
    Text,
    between,
    percent,
    size,
)

Direction = Literal["new", "rising", "stable", "falling", "unclear"]
_ORDER: tuple[Direction, ...] = ("new", "rising", "stable", "falling", "unclear")


class Topic(SkillModel):
    name: Text
    # Um valor por período, do mais antigo para o mais novo.
    values: Annotated[list[Amount], size(4, 36)]


class Input(SkillModel):
    sources: Sources
    # Variação mínima, em %, para chamar de alta ou queda.
    threshold_percent: Annotated[int, between(1, 500)]
    # Soma mínima do tópico; abaixo dela, poucos casos mudam tudo.
    minimum_total: Annotated[int, between(0, 1_000_000)]
    topics: Annotated[list[Topic], size(1, 50)]


class TopicResult(SkillModel):
    name: str
    direction: Direction
    earlier_average: Number
    recent_average: Number
    change_percent: Number | None
    # Passos em que o valor subiu, entre todos os passos.
    steps_up: int
    steps: int
    total: Number


class Output(SkillOutput):
    topics: list[TopicResult]


def run(data: Input, _: SkillContext) -> Output:
    if len({len(topic.values) for topic in data.topics}) != 1:
        raise SkillError("invalid_input", "Use os mesmos períodos em todos os tópicos.")
    results = [_read(topic, data) for topic in data.topics]
    results.sort(key=lambda item: (_ORDER.index(item.direction), -(item.change_percent or 0)))
    notes = [
        "Compara a metade mais recente com a mais antiga. Não explica a causa nem prevê o futuro."
    ]
    if any(item.direction == "unclear" for item in results):
        notes.append("Tópicos com volume abaixo do mínimo não foram classificados.")
    if len(data.topics[0].values) < 8:
        notes.append("Há poucos períodos: sazonalidade e acaso podem parecer tendência.")
    return Output(topics=results, notes=notes)


def _read(topic: Topic, data: Input) -> TopicResult:
    half = len(topic.values) // 2
    earlier = sum(topic.values[:half], Decimal(0)) / half
    recent = sum(topic.values[-half:], Decimal(0)) / half
    total = sum(topic.values, Decimal(0))
    change = percent(recent - earlier, earlier)
    direction: Direction
    if total < data.minimum_total or total == 0:
        direction = "unclear"
    elif change is None:
        direction = "new"
    elif change >= data.threshold_percent:
        direction = "rising"
    elif change <= -data.threshold_percent:
        direction = "falling"
    else:
        direction = "stable"
    return TopicResult(
        name=topic.name,
        direction=direction,
        earlier_average=earlier.quantize(Decimal("0.01")),
        recent_average=recent.quantize(Decimal("0.01")),
        change_percent=change,
        steps_up=sum(b > a for a, b in zip(topic.values, topic.values[1:], strict=False)),
        steps=len(topic.values) - 1,
        total=total,
    )
