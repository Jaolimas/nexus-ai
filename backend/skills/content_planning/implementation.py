from collections import Counter
from datetime import date, timedelta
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
    percent,
    size,
)

Weekday = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
_WEEK: tuple[Weekday, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


class Channel(SkillModel):
    name: Text
    weekdays: Annotated[list[Weekday], size(1, 7)]
    hours_per_piece: Amount


class Input(SkillModel):
    sources: Sources
    start: date
    end: date
    channels: Annotated[list[Channel], size(1, 10)]
    topics: Annotated[list[Text], size(1, 100)]
    hours_available_per_week: Amount


class Piece(SkillModel):
    day: date
    channel: str
    topic: str | None


class Week(SkillModel):
    starts_on: date
    pieces: int
    hours: Number
    load_percent: Number | None
    fits: bool


class Output(SkillOutput):
    calendar: list[Piece]
    weeks: list[Week]
    pieces_without_topic: int
    unused_topics: list[str]
    fits_capacity: bool


def run(data: Input, _: SkillContext) -> Output:
    if not 0 <= (data.end - data.start).days <= 92:
        raise SkillError("invalid_input", "Planeje de 1 a 93 dias, com o início antes do fim.")
    if len({channel.name.lower() for channel in data.channels}) != len(data.channels):
        raise SkillError("invalid_input", "Há canais repetidos.")
    slots: list[tuple[date, Channel]] = []
    day = data.start
    while day <= data.end:
        slots += [
            (day, channel) for channel in data.channels if _WEEK[day.weekday()] in channel.weekdays
        ]
        day += timedelta(days=1)
    if not slots:
        raise SkillError("invalid_input", "Nenhum dia do período combina com os dias dos canais.")
    if len(slots) > 200:
        raise SkillError("too_large", "O plano passa de 200 publicações. Reduza o período.")
    # Cada assunto é usado uma vez: repetir é uma decisão de quem planeja, não da conta.
    pieces = [
        Piece(day=when, channel=channel.name, topic=topic)
        for (when, channel), topic in zip(slots, [*data.topics, *[None] * len(slots)], strict=False)
    ]
    amount: Counter[date] = Counter()
    effort: dict[date, Decimal] = {}
    for when, channel in slots:
        monday = when - timedelta(days=when.weekday())
        amount[monday] += 1
        effort[monday] = effort.get(monday, Decimal(0)) + channel.hours_per_piece
    weeks = [
        Week(
            starts_on=monday,
            pieces=amount[monday],
            hours=effort[monday],
            load_percent=percent(effort[monday], data.hours_available_per_week),
            fits=effort[monday] <= data.hours_available_per_week,
        )
        for monday in sorted(effort)
    ]
    empty = max(len(slots) - len(data.topics), 0)
    notes = ["É um rascunho de calendário: nada foi agendado nem publicado."]
    if empty:
        notes.append(f"Faltam assuntos para {empty} publicações.")
    if any(not week.fits for week in weeks):
        notes.append("Há semanas com mais trabalho do que horas. Reduza canais ou frequência.")
    return Output(
        calendar=pieces,
        weeks=weeks,
        pieces_without_topic=empty,
        unused_topics=data.topics[len(slots) :],
        fits_capacity=all(week.fits for week in weeks),
        notes=notes,
    )
