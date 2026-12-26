import re
from typing import Annotated, Literal

from backend.skills.contracts import (
    SkillContext,
    SkillError,
    SkillModel,
    SkillOutput,
    Sources,
    Text,
    size,
)
from backend.skills.library.evidence import plain_text, quoted
from backend.skills.library.text import comparable

Reason = Literal["not_in_source", "personal_contact", "missing_requirement", "duplicate"]

# Endereços de uma área da empresa, e não de uma pessoa.
_SHARED = re.compile(
    r"(contato|comercial|vendas|atendimento|sac|info|suporte|marketing|imprensa|parcerias|hello)"
    r"[\w.+-]*@",
    re.I,
)
_MOBILE = re.compile(r"\(?\b\d{2}\)?[\s-]?9\d{4}[\s-]?\d{4}\b")
_CPF = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")


class Candidate(SkillModel):
    company: Text
    segment: Text
    # Trecho da fonte que mostra por que esta empresa interessa.
    quote: Text
    contact: str | None
    # Uma resposta por exigência, na ordem delas. Nula quando não se sabe.
    meets: list[bool | None]
    sources: Sources


class Input(SkillModel):
    requirements: Annotated[list[Text], size(0, 12)]
    candidates: Annotated[list[Candidate], size(1, 60)]


class Accepted(SkillModel):
    company: str
    segment: str
    contact: str | None
    to_confirm: list[str]
    sources: list[str]


class Rejected(SkillModel):
    company: str
    reason: Reason


class Output(SkillOutput):
    accepted: list[Accepted]
    rejected: list[Rejected]


def run(data: Input, context: SkillContext) -> Output:
    accepted: list[Accepted] = []
    rejected: list[Rejected] = []
    seen: set[str] = set()
    for item in data.candidates:
        if len(item.meets) != len(data.requirements):
            raise SkillError(
                "invalid_input", f"{item.company}: envie uma resposta, ou nulo, por exigência."
            )
        reason = _problem(item, context, seen)
        if reason:
            # O contato recusado não volta no resultado, para não ser copiado adiante.
            rejected.append(Rejected(company=item.company, reason=reason))
            continue
        seen.add(_key(item.company))
        accepted.append(
            Accepted(
                company=item.company,
                segment=item.segment,
                contact=item.contact,
                to_confirm=[
                    text
                    for text, met in zip(data.requirements, item.meets, strict=True)
                    if met is None
                ],
                sources=item.sources,
            )
        )
    return Output(
        accepted=accepted,
        rejected=rejected,
        notes=[
            "Só empresas citadas nas fontes consultadas. Não é uma lista completa do mercado.",
            "Confirme se a empresa aceita contato comercial antes de abordar.",
        ],
    )


def _key(company: str) -> str:
    plain = re.sub(r"[^\w\s]", " ", comparable(company))
    return " ".join(re.sub(r"\b(ltda|me|epp|eireli|s a|sa|inc|llc)\b", " ", plain).split())


def _problem(item: Candidate, context: SkillContext, seen: set[str]) -> Reason | None:
    texts = [context.text(source) for source in item.sources]
    named = any(comparable(item.company) in comparable(plain_text(text)) for text in texts)
    if not named or not any(quoted(item.quote, text) for text in texts):
        return "not_in_source"
    contact = item.contact or ""
    personal = "@" in contact and not _SHARED.search(contact)
    if personal or _MOBILE.search(contact) or _CPF.search(contact):
        return "personal_contact"
    if False in item.meets:
        return "missing_requirement"
    return "duplicate" if _key(item.company) in seen else None
