import re
from typing import Annotated, Literal

from pydantic import AfterValidator

from backend.skills.contracts import (
    Number,
    SkillContext,
    SkillModel,
    SkillOutput,
    Sources,
    Text,
    size,
)
from backend.skills.library.evidence import plain_text
from backend.skills.library.numbers import unsupported_numbers
from backend.skills.library.text import comparable, sentences

Channel = Literal[
    "google_ads_headline",
    "google_ads_description",
    "meta_title",
    "meta_description",
    "email_subject",
    "email_body",
    "instagram_caption",
    "linkedin_post",
    "sms",
    "landing_page",
]
_LIMITS: dict[Channel, int] = {
    "google_ads_headline": 30,
    "google_ads_description": 90,
    "meta_title": 60,
    "meta_description": 160,
    "email_subject": 60,
    "instagram_caption": 2200,
    "linkedin_post": 3000,
    "sms": 160,
}
_LONG_SENTENCE = 25
# Promessas que exigem prova e que o consumidor pode cobrar.
_RISKY = re.compile(
    r"\b(garantid[oa]s?|garantimos|o melhor d[oae]|a melhor d[oae]|numero 1|n 1|unic[oa] d[oae]|"
    r"100%|sem risco|cura|milagros[oa]|para sempre|resultado imediato|todos os clientes)",
)


def _copy(value: str) -> str:
    if not 1 <= len(value.strip()) <= 5000:
        raise ValueError("escreva de 1 a 5000 caracteres")
    return value.strip()


class Piece(SkillModel):
    name: Text
    channel: Channel
    text: Annotated[str, AfterValidator(_copy)]


class Input(SkillModel):
    sources: Sources
    required_terms: Annotated[list[Text], size(0, 20)]
    forbidden_terms: Annotated[list[Text], size(0, 50)]
    pieces: Annotated[list[Piece], size(1, 40)]


class PieceResult(SkillModel):
    name: str
    channel: Channel
    characters: int
    limit: int | None
    fits: bool
    long_sentences: int
    numbers_without_source: list[Number]
    claims_to_prove: list[str]
    forbidden_found: list[str]
    missing_terms: list[str]
    ready: bool


class Output(SkillOutput):
    pieces: list[PieceResult]
    to_fix: list[str]


def run(data: Input, context: SkillContext) -> Output:
    known = "\n".join(plain_text(context.text(source)) for source in data.sources)
    results = [_check(piece, data, known) for piece in data.pieces]
    return Output(
        pieces=results,
        to_fix=[item.name for item in results if not item.ready],
        notes=[
            "Confere tamanho, números, termos e promessas. Não mede se o texto convence.",
            "Os limites de tamanho mudam com o tempo: confirme no canal antes de publicar.",
        ],
    )


def _check(piece: Piece, data: Input, known: str) -> PieceResult:
    plain = comparable(piece.text)
    limit = _LIMITS.get(piece.channel)
    numbers = unsupported_numbers(piece.text, known)
    risky = [match.group() for match in _RISKY.finditer(plain)]
    forbidden = [term for term in data.forbidden_terms if comparable(term) in plain]
    fits = limit is None or len(piece.text) <= limit
    return PieceResult(
        name=piece.name,
        channel=piece.channel,
        characters=len(piece.text),
        limit=limit,
        fits=fits,
        long_sentences=sum(len(item.split()) > _LONG_SENTENCE for item in sentences(piece.text)),
        numbers_without_source=numbers,
        claims_to_prove=risky,
        forbidden_found=forbidden,
        # Informativo: um título curto não precisa trazer todos os termos.
        missing_terms=[term for term in data.required_terms if comparable(term) not in plain],
        ready=fits and not (numbers or risky or forbidden),
    )
