from typing import Annotated, Literal

from backend.skills.contracts import (
    SkillContext,
    SkillError,
    SkillModel,
    SkillOutput,
    Sources,
    Text,
    between,
    size,
)
from backend.skills.library.evidence import day, quoted
from backend.skills.library.text import comparable

Coverage = Literal["none", "single", "multiple"]


class Finding(SkillModel):
    # Número da pergunta que isto responde; 1 é a primeira.
    question: int
    statement: Text
    quote: Text
    publisher: Text
    published_on: str | None
    sources: Sources


class Input(SkillModel):
    reference_date: Text
    max_age_days: Annotated[int, between(1, 3650)]
    questions: Annotated[list[Text], size(1, 10)]
    findings: Annotated[list[Finding], size(1, 40)]


class FindingResult(SkillModel):
    question: int
    statement: str
    publisher: str
    published_on: str | None
    age_days: int | None
    outdated: bool | None
    verified: bool
    sources: list[str]


class QuestionResult(SkillModel):
    question: str
    coverage: Coverage
    publishers: list[str]


class Output(SkillOutput):
    questions: list[QuestionResult]
    findings: list[FindingResult]
    unanswered: list[str]
    to_review: list[str]


def run(data: Input, context: SkillContext) -> Output:
    today = day(data.reference_date)
    if today is None:
        raise SkillError("invalid_input", "reference_date: use o formato AAAA-MM-DD.")
    results = []
    for finding in data.findings:
        if not 1 <= finding.question <= len(data.questions):
            raise SkillError("invalid_input", f"A pergunta {finding.question} não existe.")
        published = day(finding.published_on)
        age = (today - published).days if published else None
        results.append(
            FindingResult(
                question=finding.question,
                statement=finding.statement,
                publisher=finding.publisher,
                published_on=published.isoformat() if published else None,
                age_days=age,
                outdated=None if age is None else age > data.max_age_days,
                verified=any(quoted(finding.quote, context.text(ref)) for ref in finding.sources),
                sources=finding.sources,
            )
        )
    questions = []
    for number, question in enumerate(data.questions, start=1):
        # Dois textos do mesmo veículo contam uma vez: não são confirmações independentes.
        publishers = {
            comparable(item.publisher): item.publisher
            for item in results
            if item.question == number and item.verified
        }
        coverage: Coverage = (
            "multiple" if len(publishers) > 1 else "single" if publishers else "none"
        )
        questions.append(
            QuestionResult(
                question=question, coverage=coverage, publishers=sorted(publishers.values())
            )
        )
    notes = ["Confere se cada trecho está na fonte. Não avalia se a fonte está certa."]
    if any(item.age_days is None for item in results):
        notes.append("Há achados sem data de publicação: não dá para saber se são atuais.")
    if any(item.coverage == "single" for item in questions):
        notes.append("Há perguntas respondidas por um só veículo, sem confirmação independente.")
    return Output(
        questions=questions,
        findings=results,
        unanswered=[item.question for item in questions if item.coverage == "none"],
        to_review=[item.statement for item in results if not item.verified or item.outdated],
        notes=notes,
    )
