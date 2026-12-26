from decimal import Decimal
from statistics import median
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


class Company(SkillModel):
    name: Text
    is_ours: bool
    price: Amount | None
    # Uma resposta por critério, na ordem dos critérios. Nula quando não se sabe.
    meets: list[bool | None]


class Input(SkillModel):
    sources: Sources
    currency: Text
    criteria: Annotated[list[Text], size(1, 20)]
    companies: Annotated[list[Company], size(2, 20)]


class CompanyResult(SkillModel):
    name: str
    is_ours: bool
    price: Number | None
    # Diferença para a mediana dos outros preços conhecidos.
    price_difference_percent: Number | None
    met: int
    known: int
    unknown: list[str]


class Output(SkillOutput):
    currency: str
    companies: list[CompanyResult]
    # O que metade ou mais dos concorrentes conhecidos oferece e nós não.
    gaps: list[str]
    # O que oferecemos e nenhum concorrente conhecido oferece.
    advantages: list[str]


def run(data: Input, _: SkillContext) -> Output:
    names = [company.name.casefold() for company in data.companies]
    if len(set(names)) != len(names):
        raise SkillError("invalid_input", "Há empresas repetidas.")
    ours = [company for company in data.companies if company.is_ours]
    if len(ours) > 1:
        raise SkillError("invalid_input", "Marque no máximo uma empresa como nossa.")
    for company in data.companies:
        if len(company.meets) != len(data.criteria):
            raise SkillError(
                "invalid_input", f"{company.name}: envie uma resposta, ou nulo, por critério."
            )
    gaps, advantages = [], []
    for index, criterion in enumerate(data.criteria):
        rivals = [
            company.meets[index]
            for company in data.companies
            if not company.is_ours and company.meets[index] is not None
        ]
        if not ours or not rivals:
            continue
        if ours[0].meets[index] is False and sum(map(bool, rivals)) * 2 >= len(rivals):
            gaps.append(criterion)
        if ours[0].meets[index] and not any(rivals):
            advantages.append(criterion)
    notes = ["Compara só o que foi informado, sem medir qualidade nem satisfação de clientes."]
    if not ours:
        notes.append("Nenhuma empresa foi marcada como nossa: não há lacunas nem vantagens.")
    if any(None in company.meets for company in data.companies):
        notes.append("Há critérios desconhecidos: não trate ausência de informação como ausência.")
    return Output(
        currency=data.currency,
        companies=[_result(company, data) for company in data.companies],
        gaps=gaps,
        advantages=advantages,
        notes=notes,
    )


def _result(company: Company, data: Input) -> CompanyResult:
    others = [c.price for c in data.companies if c is not company and c.price is not None]
    difference = None
    if company.price is not None and others:
        middle = Decimal(median(others))
        difference = percent(company.price - middle, middle)
    return CompanyResult(
        name=company.name,
        is_ours=company.is_ours,
        price=company.price,
        price_difference_percent=difference,
        met=sum(answer is True for answer in company.meets),
        known=sum(answer is not None for answer in company.meets),
        unknown=[
            criterion
            for criterion, answer in zip(data.criteria, company.meets, strict=True)
            if answer is None
        ],
    )
