"""Cotações diárias pela Alpha Vantage. Exige ALPHA_VANTAGE_API_KEY, enviada no endereço."""

import re
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

from pydantic import field_validator

from backend.integrations.contracts import (
    Arguments,
    Connector,
    Fetch,
    IntegrationError,
    Limit,
    Reading,
    not_found,
)

_URL = "https://www.alphavantage.co/query"
_SYMBOL = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,14}")
_SESSIONS = 30


class PriceArguments(Arguments):
    symbol: str

    @field_validator("symbol")
    @classmethod
    def valid_symbol(cls, value: str) -> str:
        value = value.strip().upper()
        if not _SYMBOL.fullmatch(value):
            raise ValueError("use o código da ação, como IBM ou PETR4.SA")
        return value


def read(arguments: PriceArguments, fetch: Fetch) -> Reading:
    params = {
        "function": "TIME_SERIES_DAILY",
        "symbol": arguments.symbol,
        "outputsize": "compact",
    }
    raw: Any = fetch.json(_URL, params)
    if "apikey" in str(raw.get("Error Message", "")):
        raise IntegrationError(
            "unauthorized",
            "A Alpha Vantage recusou a chave. Confira ALPHA_VANTAGE_API_KEY no .env.",
        )
    if "Error Message" in raw:
        raise not_found(f"A Alpha Vantage não conhece o código {arguments.symbol}.")
    if "Time Series (Daily)" not in raw and ("Information" in raw or "Note" in raw):
        # O aviso original pode repetir a chave: não o repassamos nem guardamos.
        raise IntegrationError(
            "rate_limited",
            "A Alpha Vantage recusou a consulta, em geral por limite de uso ou chave inválida.",
        )
    sessions = sorted(raw["Time Series (Daily)"].items())[-_SESSIONS:]
    prices = [
        {"date": day, "close": float(values["4. close"]), "volume": int(values["5. volume"])}
        for day, values in sessions
    ]
    last = date.fromisoformat(prices[-1]["date"])
    warnings = ["A fonte não informa a moeda; em geral é a da bolsa em que a ação é negociada."]
    if datetime.now(UTC).date() - last > timedelta(days=7):
        warnings.append(f"A cotação mais recente é de {last.isoformat()}.")
    if any(not price["volume"] for price in prices):
        warnings.append("Datas com volume zero não tiveram negociação.")
    return Reading(
        data={
            "symbol": arguments.symbol,
            "timezone": raw["Meta Data"]["5. Time Zone"],
            "prices": prices,
        },
        raw=raw,
        source_url=f"{_URL}?{urlencode(params)}",
        warnings=warnings,
    )


CONNECTOR = Connector(
    id="alpha_vantage",
    version=1,
    name="Alpha Vantage",
    provides="Preços diários de ações do Brasil e do exterior",
    tool="stock_prices",
    tool_label="Consultar cotações",
    tool_description=(
        "Fechamento e volume dos últimos 30 pregões de uma ação. Ações da B3 usam o sufixo .SA. "
        "São só 25 consultas por dia. Serve para análise, nunca para recomendar investimento."
    ),
    arguments=PriceArguments,
    read=read,
    probe=PriceArguments(symbol="IBM"),
    hosts=("www.alphavantage.co",),
    cache_seconds=6 * 3600,
    limits=(Limit(25, 86_400),),
    attribution="Fonte: Alpha Vantage",
    terms="Plano gratuito de 25 consultas por dia. Cotações de fim de dia, não em tempo real.",
    terms_url="https://www.alphavantage.co/support/",
    key_setting="alpha_vantage_api_key",
    key_param="apikey",
)
