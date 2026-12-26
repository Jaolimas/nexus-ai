from collections.abc import Callable, Sequence
from decimal import Decimal
from typing import Annotated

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
from backend.skills.library.evidence import day

_WEEKDAYS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
_FEW = 3


class Post(SkillModel):
    name: Text
    format: Text
    published_on: Text
    reach: Amount
    likes: Amount
    comments: Amount
    shares: Amount
    saves: Amount


class Input(SkillModel):
    sources: Sources
    posts: Annotated[list[Post], size(2, 200)]


class Group(SkillModel):
    name: str
    posts: int
    reach: Number
    engagement_percent: Number
    # Grupos com menos de três publicações não sustentam uma conclusão.
    enough: bool


class Highlight(SkillModel):
    name: str
    engagement_percent: Number


class Output(SkillOutput):
    posts: int
    reach: Number
    engagement_percent: Number
    by_format: list[Group]
    by_weekday: list[Group]
    best: Highlight
    worst: Highlight


def run(data: Input, _: SkillContext) -> Output:
    if any(day(post.published_on) is None for post in data.posts):
        raise SkillError("invalid_input", "published_on: use o formato AAAA-MM-DD.")
    seen = [post for post in data.posts if post.reach > 0]
    if len(seen) < 2:
        raise SkillError("insufficient_data", "São necessárias duas publicações com alcance.")
    ordered = sorted(seen, key=lambda post: -_rate([post]))
    notes = [
        "Engajamento é curtidas, comentários, compartilhamentos e salvamentos sobre o alcance.",
        "Um formato melhor aqui pode ter ido bem pelo assunto, não pelo formato.",
    ]
    if len(seen) < 10:
        notes.append("Há menos de 10 publicações: trate o resultado como indício.")
    if len(seen) < len(data.posts):
        notes.append("Publicações sem alcance ficaram de fora.")
    return Output(
        posts=len(seen),
        reach=_total(seen),
        engagement_percent=_rate(seen),
        by_format=_groups(seen, lambda post: post.format.strip().lower()),
        by_weekday=_groups(seen, _weekday),
        best=Highlight(name=ordered[0].name, engagement_percent=_rate(ordered[:1])),
        worst=Highlight(name=ordered[-1].name, engagement_percent=_rate(ordered[-1:])),
        notes=notes,
    )


def _weekday(post: Post) -> str:
    published = day(post.published_on)
    return _WEEKDAYS[published.weekday()] if published else ""


def _total(posts: Sequence[Post]) -> Decimal:
    return sum((post.reach for post in posts), Decimal(0))


def _rate(posts: Sequence[Post]) -> Decimal:
    actions = sum((p.likes + p.comments + p.shares + p.saves for p in posts), Decimal(0))
    return percent(actions, _total(posts)) or Decimal(0)


def _groups(posts: Sequence[Post], key: Callable[[Post], str]) -> list[Group]:
    found: dict[str, list[Post]] = {}
    for post in posts:
        found.setdefault(key(post), []).append(post)
    groups = [
        Group(
            name=name,
            posts=len(items),
            reach=_total(items),
            engagement_percent=_rate(items),
            enough=len(items) >= _FEW,
        )
        for name, items in found.items()
    ]
    return sorted(groups, key=lambda group: (not group.enough, -group.engagement_percent))
