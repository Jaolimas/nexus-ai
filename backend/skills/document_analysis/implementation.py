import re
from collections.abc import Iterable
from datetime import date
from typing import Annotated

from backend.skills.contracts import (
    Number,
    SkillContext,
    SkillError,
    SkillModel,
    SkillOutput,
    Sources,
    Text,
    rounded,
    size,
)
from backend.skills.library.text import digits_only, sentences, valid_cnpj, valid_cpf

_LIMIT = 200_000
_MOST = 40

_MONTHS = [
    *("janeiro", "fevereiro", "março", "abril", "maio", "junho"),
    *("julho", "agosto", "setembro", "outubro", "novembro", "dezembro"),
]
_NUMERIC_DATE = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b")
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_WRITTEN_DATE = re.compile(rf"\b(\d{{1,2}})º? de ({'|'.join(_MONTHS)}) de (\d{{4}})\b", re.I)
_MONEY = re.compile(
    r"(?:R\$|US\$|€|£|\$)\s?\d[\d.,]*\d?(?:\s(?:mil|milh(?:ão|ões)|bilh(?:ão|ões)))?", re.I
)
_PERCENT = re.compile(r"\b\d{1,9}(?:[.,]\d{1,9})?\s?%")
_EMAIL = re.compile(r"\b[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,4}\b")
_LINK = re.compile(r"\bhttps?://[^\s<>\"')]{3,500}")
_CNPJ = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")
_CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
_DUTY = re.compile(
    r"\b(?:dever[áã]o?|obriga(?:-se|ç)|prazo|até o dia|vencimento|multa|rescis|mult[ao]s|"
    r"penalidade|vigência|renova)",
    re.I,
)


class Input(SkillModel):
    # Cada fonte é lida por inteiro, direto do registro: não copie o texto.
    sources: Sources
    # Palavras ou expressões a procurar. Vazio para só extrair os dados.
    terms: Annotated[list[Text], size(0, 20)]


class Term(SkillModel):
    term: str
    occurrences: int
    excerpts: list[str]


class Document(SkillModel):
    source: str
    words: int
    reading_minutes: Number
    dates: list[date]
    amounts: list[str]
    percentages: list[str]
    emails: list[str]
    links: list[str]
    companies: list[str]
    # Quantos CPFs válidos aparecem. O número não é repetido.
    personal_ids: int
    terms: list[Term]
    # Frases que falam de prazo, multa, obrigação ou vigência.
    commitments: list[str]


class Output(SkillOutput):
    documents: list[Document]


def run(data: Input, context: SkillContext) -> Output:
    documents = []
    notes = [
        "Extração por padrões de texto: pode deixar passar o que está escrito de outra forma. "
        "Não é análise jurídica.",
    ]
    for source in dict.fromkeys(data.sources):
        text = context.text(source)
        if len(text) > _LIMIT:
            raise SkillError("too_large", f"{source} passa de {_LIMIT} caracteres.")
        document = _read(source, text, data.terms)
        documents.append(document)
        if document.personal_ids or document.emails:
            notes.append(f"{source} tem dados pessoais. Não os repita sem necessidade.")
        notes += [f"{source} não menciona: {t.term}." for t in document.terms if not t.occurrences]
    return Output(documents=documents, notes=notes)


def _read(source: str, text: str, terms: list[str]) -> Document:
    phrases = sentences(text)
    words = len(re.findall(r"\w+", text))
    companies = [found for found in _CNPJ.findall(text) if valid_cnpj(digits_only(found))]
    people = {digits_only(found) for found in _CPF.findall(text) if valid_cpf(digits_only(found))}
    return Document(
        source=source,
        words=words,
        reading_minutes=rounded(words / 200, 1),
        dates=sorted(set(_dates(text)))[:_MOST],
        amounts=_unique(found.strip(".,") for found in _MONEY.findall(text)),
        percentages=_unique(_PERCENT.findall(text)),
        emails=_unique(_EMAIL.findall(text)),
        links=_unique(found.rstrip(".,;") for found in _LINK.findall(text)),
        companies=_unique(companies),
        personal_ids=len(people),
        terms=[_find(term, text, phrases) for term in terms],
        commitments=[phrase[:400] for phrase in phrases if _DUTY.search(phrase)][:_MOST],
    )


def _unique(items: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(items))[:_MOST]


def _dates(text: str) -> Iterable[date]:
    # Datas numéricas são lidas à brasileira: dia, mês, ano.
    parts = [(int(y), int(m), int(d)) for d, m, y in _NUMERIC_DATE.findall(text)]
    parts += [(int(y), int(m), int(d)) for y, m, d in _ISO_DATE.findall(text)]
    parts += [
        (int(y), _MONTHS.index(month.lower()) + 1, int(d))
        for d, month, y in _WRITTEN_DATE.findall(text)
    ]
    for year, month, day in parts:
        try:
            yield date(year, month, day)
        except ValueError:
            continue


def _find(term: str, text: str, phrases: list[str]) -> Term:
    wanted = term.lower()
    return Term(
        term=term,
        occurrences=text.lower().count(wanted),
        excerpts=[phrase[:400] for phrase in phrases if wanted in phrase.lower()][:5],
    )
