"""Pesquisa de notícias pela NewsAPI. Exige NEWS_API_KEY, enviada em um cabeçalho."""

from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from urllib.parse import urlencode

from pydantic import field_validator

from backend.integrations.connectors.news import clean, newest, web_address
from backend.integrations.contracts import (
    Arguments,
    Connector,
    Fetch,
    Limit,
    Reading,
    not_found,
    public_text,
    within,
)

_URL = "https://newsapi.org/v2/everything"


class SearchArguments(Arguments):
    query: str
    language: Literal["pt", "en"]
    days: int

    @field_validator("query")
    @classmethod
    def only_public_terms(cls, value: str) -> str:
        return public_text(value)

    @field_validator("days")
    @classmethod
    def recent(cls, value: int) -> int:
        # O plano gratuito alcança um mês.
        return within(value, 1, 29)


def read(arguments: SearchArguments, fetch: Fetch) -> Reading:
    since = datetime.now(UTC).date() - timedelta(days=arguments.days)
    params = {
        "q": arguments.query,
        "language": arguments.language,
        "from": since.isoformat(),
        "sortBy": "publishedAt",
        "pageSize": "10",
    }
    raw: Any = fetch.json(_URL, params)
    items = []
    dates = []
    for article in raw["articles"]:
        address = web_address(article["url"])
        title = clean(article["title"], 200)
        if not address or not title:
            continue
        published = datetime.fromisoformat(article["publishedAt"])
        dates.append(published)
        items.append(
            {
                "title": title,
                "summary": clean(article["description"]),
                "outlet": clean(article["source"]["name"], 80),
                "url": address,
                "published_at": published.isoformat(),
            }
        )
    if not items:
        raise not_found("A NewsAPI não encontrou notícias para esta pesquisa.")
    return Reading(
        data={"query": arguments.query, "total_found": raw["totalResults"], "items": items},
        raw=raw,
        source_url=f"{_URL}?{urlencode(params)}",
        published_at=newest(dates),
        warnings=["No plano gratuito, as notícias chegam com 24 horas de atraso."],
    )


CONNECTOR = Connector(
    id="newsapi",
    version=1,
    name="NewsAPI",
    provides="Pesquisa de notícias por assunto em veículos do mundo todo",
    tool="news_search",
    tool_label="Pesquisar notícias",
    tool_description=(
        "Pesquisa notícias por assunto nos últimos `days` dias (1 a 29). Use só termos públicos: "
        "a pesquisa sai da empresa."
    ),
    arguments=SearchArguments,
    read=read,
    probe=SearchArguments(query="economia", language="pt", days=7),
    hosts=("newsapi.org",),
    cache_seconds=3600,
    limits=(Limit(100, 86_400),),
    attribution="Fonte: NewsAPI e o veículo citado em cada notícia",
    terms=(
        "O plano gratuito é só para desenvolvimento e testes: 100 consultas por dia. Publicar o "
        "projeto exige um plano pago."
    ),
    terms_url="https://newsapi.org/pricing",
    key_setting="news_api_key",
    key_header="X-Api-Key",
)
