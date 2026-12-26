"""Últimas notícias da Agência Brasil (EBC) pelos feeds RSS públicos. Não exige chave."""

import hashlib
from email.utils import parsedate_to_datetime
from typing import Literal
from xml.etree import ElementTree

from backend.integrations.connectors.news import clean, newest, web_address
from backend.integrations.contracts import (
    Arguments,
    Connector,
    Fetch,
    Limit,
    Reading,
    invalid_response,
)

_HOST = "agenciabrasil.ebc.com.br"

Section = Literal[
    "ultimasnoticias",
    "economia",
    "politica",
    "internacional",
    "geral",
    "justica",
    "saude",
    "educacao",
    "meio-ambiente",
]


class NewsArguments(Arguments):
    section: Section


def read(arguments: NewsArguments, fetch: Fetch) -> Reading:
    url = f"https://{_HOST}/rss/{arguments.section}/feed.xml"
    body = fetch.text(url)
    # Um feed não precisa de DTD. Sem ela não há entidades para expandir.
    if "<!DOCTYPE" in body or "<!ENTITY" in body:
        raise invalid_response("Agência Brasil")
    try:
        root = ElementTree.fromstring(body)  # noqa: S314 (sem DTD, recusada acima)
    except ElementTree.ParseError as error:
        raise invalid_response("Agência Brasil") from error
    items = []
    dates = []
    for item in root.iter("item"):
        address = web_address(item.findtext("link"), _HOST)
        title = clean(item.findtext("title"), 200)
        if not address or not title:
            continue
        published = parsedate_to_datetime(item.findtext("pubDate") or "")
        dates.append(published)
        items.append(
            {
                "title": title,
                "summary": clean(item.findtext("description")),
                "url": address,
                "published_at": published.isoformat(),
            }
        )
    if not items:
        raise invalid_response("Agência Brasil")
    return Reading(
        data={"section": arguments.section, "items": items[:10]},
        # O feed traz as matérias inteiras. Guardamos título, trecho, link e a impressão digital
        # do original, sem copiar o texto completo.
        raw={"sha256": hashlib.sha256(body.encode()).hexdigest(), "items": items},
        source_url=url,
        published_at=newest(dates),
        warnings=["Só as matérias mais recentes da seção; não é uma pesquisa no acervo."],
    )


CONNECTOR = Connector(
    id="agencia_brasil",
    version=1,
    name="Agência Brasil",
    provides="Últimas notícias do Brasil por editoria",
    tool="latest_news",
    tool_label="Ler a Agência Brasil",
    tool_description=(
        "As 10 notícias mais recentes de uma editoria da Agência Brasil, com título, resumo, link "
        "e data. Não pesquisa por assunto."
    ),
    arguments=NewsArguments,
    read=read,
    probe=NewsArguments(section="economia"),
    hosts=(_HOST,),
    cache_seconds=15 * 60,
    # O robots.txt do site pede 10 segundos entre acessos.
    limits=(Limit(6, 60),),
    attribution="Fonte: Agência Brasil",
    terms=(
        "Uso jornalístico permitido com citação da fonte. Reprodução comercial depende de "
        "autorização da EBC. A NEXUS guarda título, trecho e link, não a matéria."
    ),
    terms_url="https://agenciabrasil.ebc.com.br/sobre",
)
