"""Indicadores do IBGE pela API de agregados, a mesma base do SIDRA. Não exige chave."""

from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import quote

from pydantic import field_validator

from backend.integrations.connectors.places import STATES, parse_place, plain
from backend.integrations.contracts import (
    Arguments,
    Connector,
    Fetch,
    Limit,
    Reading,
    not_found,
    within,
)

_API = "https://servicodados.ibge.gov.br/api"

Indicator = Literal[
    "ipca_mensal",
    "ipca_12_meses",
    "desemprego",
    "renda_media",
    "pib_anual",
    "pib_trimestral",
    "varejo_12_meses",
    "populacao",
]
Level = Literal["Brasil", "estado", "município"]


@dataclass(frozen=True)
class _Series:
    table: int
    variable: int
    name: str
    frequency: Literal["mês", "trimestre", "ano"]
    levels: tuple[Level, ...]
    unit: str
    scale: int = 1
    category: str | None = None


_SERIES: dict[Indicator, _Series] = {
    "ipca_mensal": _Series(1737, 63, "IPCA, variação no mês", "mês", ("Brasil",), "%"),
    "ipca_12_meses": _Series(
        1737, 2265, "IPCA, variação acumulada em 12 meses", "mês", ("Brasil",), "%"
    ),
    "desemprego": _Series(
        4099, 4099, "Taxa de desocupação", "trimestre", ("Brasil", "estado"), "%"
    ),
    "renda_media": _Series(
        6472,
        5933,
        "Rendimento médio mensal real do trabalho",
        "trimestre",
        ("Brasil", "estado"),
        "reais",
    ),
    "pib_anual": _Series(
        5938,
        37,
        "PIB a preços correntes",
        "ano",
        ("Brasil", "estado", "município"),
        "reais",
        scale=1000,
    ),
    "pib_trimestral": _Series(
        5932,
        6564,
        "PIB, variação contra o trimestre anterior",
        "trimestre",
        ("Brasil",),
        "%",
        category="11255[90707]",
    ),
    "varejo_12_meses": _Series(
        8880,
        11711,
        "Volume de vendas do varejo, variação acumulada em 12 meses",
        "mês",
        ("Brasil", "estado"),
        "%",
        category="11046[56734]",
    ),
    "populacao": _Series(
        6579,
        9324,
        "População residente estimada",
        "ano",
        ("Brasil", "estado", "município"),
        "pessoas",
    ),
}


class IbgeArguments(Arguments):
    indicator: Indicator
    place: str
    periods: int

    @field_validator("place")
    @classmethod
    def known_place(cls, value: str) -> str:
        parse_place(value)
        return " ".join(value.split())

    @field_validator("periods")
    @classmethod
    def few_periods(cls, value: int) -> int:
        return within(value, 1, 24)


def _period(code: str, frequency: str) -> str:
    if frequency == "ano":
        return code
    year, part = code[:4], int(code[4:])
    return f"{year}-T{part}" if frequency == "trimestre" else f"{year}-{part:02d}"


def _value(text: str, scale: int) -> float | int | None:
    # O IBGE usa "..", "..." e "X" quando não há valor ou ele não pode ser divulgado.
    try:
        number = float(text) if "." in text else int(text)
    except ValueError:
        return None
    return number * scale


def _locality(fetch: Fetch, place: str) -> tuple[Level, str]:
    parsed = parse_place(place)
    if parsed.state is None:
        return "Brasil", "N1[all]"
    code, state_name = STATES[parsed.state]
    if parsed.city is None:
        return "estado", f"N3[{code}]"
    cities = fetch.json(f"{_API}/v1/localidades/estados/{code}/municipios")
    for city in cities:
        if plain(city["nome"]) == plain(parsed.city):
            return "município", f"N6[{int(city['id'])}]"
    raise not_found(f"O IBGE não tem um município chamado {parsed.city} em {state_name}.")


def read(arguments: IbgeArguments, fetch: Fetch) -> Reading:
    series = _SERIES[arguments.indicator]
    level, locality = _locality(fetch, arguments.place)
    if level not in series.levels:
        raise not_found(
            f"{series.name} não existe para {level}. Disponível para: {', '.join(series.levels)}."
        )
    query = f"localidades={locality}"
    if series.category:
        query += f"&classificacao={series.category}"
    url = (
        f"{_API}/v3/agregados/{series.table}/periodos/-{arguments.periods}"
        f"/variaveis/{series.variable}?{quote(query, safe='=&')}"
    )
    raw: Any = fetch.json(url)
    if not raw:
        raise not_found(f"O IBGE não tem {series.name} para {arguments.place}.")
    found = raw[0]["resultados"][0]["series"][0]
    values = [
        {"period": _period(code, series.frequency), "value": _value(text, series.scale)}
        for code, text in sorted(found["serie"].items())
    ]
    warnings = []
    if any(item["value"] is None for item in values):
        warnings.append("O IBGE não divulgou valor para um ou mais períodos.")
    return Reading(
        data={
            "indicator": series.name,
            "place": found["localidade"]["nome"],
            "unit": series.unit,
            "frequency": series.frequency,
            "table": series.table,
            "values": values,
        },
        raw=raw,
        source_url=url,
        warnings=warnings,
    )


CONNECTOR = Connector(
    id="ibge",
    version=1,
    name="IBGE",
    provides="Inflação, desemprego, renda, PIB, varejo e população do Brasil",
    tool="ibge_indicators",
    tool_label="Consultar o IBGE",
    tool_description=(
        "Indicadores oficiais do IBGE, os `periods` mais recentes (1 a 24). `place`: Brasil, sigla "
        "do estado ou Cidade/UF. Só pib_anual e populacao existem por município; ipca e "
        "pib_trimestral, só para o Brasil."
    ),
    arguments=IbgeArguments,
    read=read,
    probe=IbgeArguments(indicator="ipca_12_meses", place="Brasil", periods=1),
    hosts=("servicodados.ibge.gov.br",),
    cache_seconds=6 * 3600,
    # O IBGE não publica um limite. Este é nosso, para não sobrecarregar um serviço público.
    limits=(Limit(60, 60),),
    attribution="Fonte: IBGE",
    terms="Dados públicos e gratuitos. Cite o IBGE como fonte.",
    terms_url="https://servicodados.ibge.gov.br/api/docs",
)
