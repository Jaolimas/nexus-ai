"""Séries do Banco Central (SGS). Não exige chave."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from itertools import groupby
from typing import Any, Literal
from urllib.parse import urlencode

from pydantic import field_validator

from backend.integrations.contracts import (
    Arguments,
    Connector,
    Fetch,
    Limit,
    Reading,
    not_found,
    within,
)

_BRASILIA = timezone(timedelta(hours=-3))

Indicator = Literal["selic_meta", "cdi_diario", "dolar", "euro", "igpm_mensal"]


@dataclass(frozen=True)
class _Series:
    code: int
    name: str
    unit: str
    # Dias corridos que cobrem um valor da série, com folga para feriados.
    days_per_value: int
    # A série repete o valor todo dia; só as mudanças interessam.
    only_changes: bool = False


_SERIES: dict[Indicator, _Series] = {
    "selic_meta": _Series(432, "Meta da taxa Selic", "% ao ano", 90, only_changes=True),
    "cdi_diario": _Series(12, "CDI", "% ao dia", 2),
    "dolar": _Series(1, "Dólar comercial, venda (PTAX)", "reais por dólar", 2),
    "euro": _Series(21619, "Euro, venda (PTAX)", "reais por euro", 2),
    "igpm_mensal": _Series(189, "IGP-M, variação no mês", "%", 31),
}


class BcbArguments(Arguments):
    indicator: Indicator
    last: int

    @field_validator("last")
    @classmethod
    def few_values(cls, value: int) -> int:
        return within(value, 1, 24)


def today() -> date:
    return datetime.now(UTC).astimezone(_BRASILIA).date()


def read(arguments: BcbArguments, fetch: Fetch) -> Reading:
    series = _SERIES[arguments.indicator]
    end = today()
    start = end - timedelta(days=arguments.last * series.days_per_value + 70)
    query = {
        "formato": "json",
        "dataInicial": start.strftime("%d/%m/%Y"),
        "dataFinal": end.strftime("%d/%m/%Y"),
    }
    url = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{series.code}/dados?{urlencode(query)}"
    raw: Any = fetch.json(url)
    points = [
        (datetime.strptime(item["data"], "%d/%m/%Y").date(), float(item["valor"])) for item in raw
    ]
    # A meta da Selic vem preenchida até a próxima reunião do Copom, no futuro.
    points = [point for point in points if point[0] <= end]
    if not points:
        raise not_found(f"O Banco Central não tem {series.name} no período pedido.")
    warnings = []
    if series.only_changes:
        latest = points[-1][0]
        points = [next(group) for _, group in groupby(points, key=lambda point: point[1])]
        if len(points) > 1:
            # O primeiro trecho começou antes da janela consultada: a data dele não é uma mudança.
            points = points[1:]
        else:
            warnings.append("Não houve mudança no período; a data é o início da consulta.")
        warnings.append(f"Cada data é o início da vigência. Valor vigente em {latest.isoformat()}.")
    return Reading(
        data={
            "indicator": series.name,
            "unit": series.unit,
            "series": series.code,
            "values": [
                {"date": day.isoformat(), "value": value}
                for day, value in points[-arguments.last :]
            ],
        },
        raw=raw,
        source_url=url,
        warnings=warnings,
    )


CONNECTOR = Connector(
    id="bcb",
    version=1,
    name="Banco Central",
    provides="Selic, CDI, dólar, euro e IGP-M",
    tool="bcb_indicators",
    tool_label="Consultar o Banco Central",
    tool_description=(
        "Séries oficiais do Banco Central, os `last` valores mais recentes (1 a 24). Em "
        "selic_meta, cada valor é uma mudança da taxa."
    ),
    arguments=BcbArguments,
    read=read,
    probe=BcbArguments(indicator="dolar", last=1),
    hosts=("api.bcb.gov.br",),
    cache_seconds=3600,
    limits=(Limit(60, 60),),
    attribution="Fonte: Banco Central do Brasil, SGS",
    terms="Dados abertos sob a licença ODbL. Cite o Banco Central como fonte.",
    terms_url="https://dadosabertos.bcb.gov.br",
)
