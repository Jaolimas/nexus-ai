import math
from decimal import Decimal
from statistics import correlation, fmean, median, quantiles, stdev
from typing import Annotated, Literal

from backend.skills.contracts import (
    Number,
    SkillContext,
    SkillError,
    SkillModel,
    SkillOutput,
    Sources,
    Text,
    between,
    rounded,
    size,
)
from backend.skills.library.statistics import t_critical, t_two_sided


class Sample(SkillModel):
    name: Text
    values: Annotated[list[Number], size(2, 500)]


class Input(SkillModel):
    sources: Sources
    samples: Annotated[list[Sample], size(1, 2)]
    # "difference" compara as médias de dois grupos; "correlation" exige pares na mesma ordem.
    test: Literal["none", "difference", "correlation"]
    confidence_percent: Annotated[int, between(80, 99)]


class Description(SkillModel):
    name: str
    count: int
    mean: Number
    median: Number
    standard_deviation: Number
    minimum: Number
    maximum: Number
    first_quartile: Number
    third_quartile: Number
    mean_low: Number
    mean_high: Number
    outliers: list[Number]


class Test(SkillModel):
    kind: Literal["difference", "correlation"]
    estimate: Number
    low: Number | None
    high: Number | None
    p_value: Number | None
    significant: bool
    reading: str


class Output(SkillOutput):
    samples: list[Description]
    test: Test | None


def run(data: Input, _: SkillContext) -> Output:
    confidence = data.confidence_percent / 100
    notes = [
        f"{sample.name} tem só {len(sample.values)} valores: a estimativa é instável."
        for sample in data.samples
        if len(sample.values) < 10
    ]
    notes.append("Os intervalos supõem observações independentes.")
    test = None
    if data.test != "none":
        if len(data.samples) != 2:
            raise SkillError("invalid_input", "Este teste precisa de duas amostras.")
        test = (_difference if data.test == "difference" else _correlation)(data, confidence)
        notes.append("Significância estatística não mostra causa nem importância prática.")
    return Output(
        samples=[_describe(sample, confidence) for sample in data.samples], test=test, notes=notes
    )


def _describe(sample: Sample, confidence: float) -> Description:
    values = [float(value) for value in sample.values]
    count, mean, deviation = len(values), fmean(values), stdev(values)
    margin = t_critical(confidence, count - 1) * deviation / math.sqrt(count)
    first, _, third = quantiles(values, n=4, method="inclusive")
    reach = 1.5 * (third - first)
    return Description(
        name=sample.name,
        count=count,
        mean=rounded(mean, 4),
        median=rounded(median(values), 4),
        standard_deviation=rounded(deviation, 4),
        minimum=min(sample.values),
        maximum=max(sample.values),
        first_quartile=rounded(first, 4),
        third_quartile=rounded(third, 4),
        mean_low=rounded(mean - margin, 4),
        mean_high=rounded(mean + margin, 4),
        outliers=[
            value for value in sample.values if not first - reach <= float(value) <= third + reach
        ],
    )


def _difference(data: Input, confidence: float) -> Test:
    """Teste t de Welch, que não supõe variâncias iguais."""
    a, b = ([float(value) for value in sample.values] for sample in data.samples)
    gap = fmean(a) - fmean(b)
    parts = [stdev(values) ** 2 / len(values) for values in (a, b)]
    error = math.sqrt(sum(parts))
    if error == 0:
        raise SkillError("insufficient_data", "As amostras não variam; não há o que testar.")
    freedom = sum(parts) ** 2 / sum(
        part**2 / (len(values) - 1) for part, values in zip(parts, (a, b), strict=True)
    )
    p_value = t_two_sided(gap / error, freedom)
    margin = t_critical(confidence, freedom) * error
    significant = p_value < 1 - confidence
    first, second = (sample.name for sample in data.samples)
    return Test(
        kind="difference",
        estimate=rounded(gap, 4),
        low=rounded(gap - margin, 4),
        high=rounded(gap + margin, 4),
        p_value=_shown(p_value),
        significant=significant,
        reading=f"A média de {first} é {'maior' if gap > 0 else 'menor'} que a de {second}."
        if significant
        else "Os dados não mostram diferença entre as médias. Isso não prova que são iguais.",
    )


def _correlation(data: Input, confidence: float) -> Test:
    a, b = ([float(value) for value in sample.values] for sample in data.samples)
    if len(a) != len(b):
        raise SkillError("invalid_input", "A correlação exige o mesmo número de valores.")
    if len(a) < 4:
        raise SkillError("insufficient_data", "A correlação exige ao menos 4 pares.")
    if stdev(a) == 0 or stdev(b) == 0:
        raise SkillError("insufficient_data", "Uma das amostras não varia.")
    r = max(-1.0, min(1.0, correlation(a, b)))
    freedom = len(a) - 2
    p_value = 0.0 if abs(r) == 1 else t_two_sided(r * math.sqrt(freedom / (1 - r * r)), freedom)
    significant = p_value < 1 - confidence
    direction = "na mesma direção" if r > 0 else "em direções opostas"
    return Test(
        kind="correlation",
        estimate=rounded(r, 4),
        low=None,
        high=None,
        p_value=_shown(p_value),
        significant=significant,
        reading=f"As duas medidas variam {direction}."
        if significant
        else "Os dados não mostram relação linear entre as medidas.",
    )


def _shown(p_value: float) -> Decimal:
    """Um valor p nunca é zero: o menor exibido, 0,0001, quer dizer "até isto"."""
    return max(rounded(p_value, 4), Decimal("0.0001"))
