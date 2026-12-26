"""Conectores e cliente HTTP, com respostas gravadas no formato real de cada fonte."""

import json
import logging
from collections.abc import Callable
from datetime import date
from typing import Any

import httpx2 as httpx
import pytest
from pydantic import ValidationError

from backend.integrations.connectors import bcb, sec_edgar
from backend.integrations.connectors.news import clean, web_address
from backend.integrations.connectors.places import Place, parse_place, plain
from backend.integrations.connectors.web_page import WebPageArguments, parse
from backend.integrations.contracts import IntegrationError, Reading, public_text
from backend.integrations.http import HttpFetch
from backend.integrations.registry import CONNECTORS

KEY = "chave-secreta-de-teste"
Handler = Callable[[httpx.Request], httpx.Response]


def fetcher(connector: str, handler: Handler, key: str | None = KEY) -> HttpFetch:
    return HttpFetch(CONNECTORS[connector], key, httpx.MockTransport(handler))


def read(connector: str, handler: Handler, **arguments: Any) -> Reading:
    item = CONNECTORS[connector]
    return item.read(item.arguments(**arguments), fetcher(connector, handler))


def always(body: Any, status: int = 200) -> Handler:
    text = body if isinstance(body, str) else json.dumps(body)
    return lambda _: httpx.Response(status, text=text)


def ibge(series: dict[str, str], place: str = "Brasil") -> list[dict[str, Any]]:
    found = {"localidade": {"id": "1", "nome": place}, "serie": series}
    return [{"id": "1", "unidade": "%", "resultados": [{"series": [found]}]}]


def test_every_connector_is_complete_and_read_only() -> None:
    assert len({item.tool for item in CONNECTORS.values()}) == len(CONNECTORS)
    for name, item in CONNECTORS.items():
        assert item.id == name and item.limits and item.attribution and item.terms
        assert bool(item.hosts) != item.any_public_host and item.terms_url.startswith("https://")
        assert bool(item.key_setting) == bool(item.key_header or item.key_param)
        schema = json.dumps(item.arguments.model_json_schema())
        assert "$defs" not in schema and "maximum" not in schema and "pattern" not in schema


# Cliente HTTP


@pytest.mark.parametrize(
    "url",
    [
        "http://servicodados.ibge.gov.br/api",
        "https://localhost/api",
        "https://169.254.169.254/latest",
        "https://servicodados.ibge.gov.br.exemplo.com/",
        "https://servicodados.ibge.gov.br@exemplo.com/",
    ],
)
def test_only_declared_https_hosts_are_reached(url: str) -> None:
    def unreachable(_: httpx.Request) -> httpx.Response:
        raise AssertionError("não deveria sair da NEXUS")

    with pytest.raises(ValueError, match="lista permitida"):
        fetcher("ibge", unreachable).text(url)


def test_redirects_are_not_followed() -> None:
    reached = []

    def handler(request: httpx.Request) -> httpx.Response:
        reached.append(request.url.host)
        return httpx.Response(302, headers={"location": "https://localhost/segredo"})

    with pytest.raises(IntegrationError):
        fetcher("ibge", handler).text("https://servicodados.ibge.gov.br/api")
    assert reached == ["servicodados.ibge.gov.br"]


@pytest.mark.parametrize(
    ("status", "code", "retry", "fault"),
    [
        (401, "unauthorized", False, True),
        (404, "not_found", False, False),
        (429, "rate_limited", False, True),
        (500, "unavailable", True, True),
        (304, "unavailable", True, True),
    ],
)
def test_status_codes_become_clear_errors(status: int, code: str, retry: bool, fault: bool) -> None:
    with pytest.raises(IntegrationError) as caught:
        fetcher("newsapi", always("x", status)).text("https://newsapi.org/v2/everything")
    assert (caught.value.code, caught.value.retry, caught.value.fault) == (code, retry, fault)


def test_oversized_and_malformed_answers_are_refused() -> None:
    url = "https://servicodados.ibge.gov.br/api"
    with pytest.raises(IntegrationError) as caught:
        fetcher("ibge", always("x" * 3_000_001)).text(url)
    assert caught.value.code == "too_large"
    with pytest.raises(IntegrationError) as caught:
        fetcher("ibge", always("<html>")).json(url)
    assert caught.value.code == "invalid_response"


def test_keys_travel_only_where_declared_and_never_leak(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="httpx2")
    seen: list[httpx.Request] = []

    def fail(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        raise httpx.ConnectError(f"falhou em {request.url}", request=request)

    for connector, url in (
        ("alpha_vantage", "https://www.alphavantage.co/query"),
        ("newsapi", "https://newsapi.org/v2/everything"),
        ("ibge", "https://servicodados.ibge.gov.br/api"),
    ):
        with pytest.raises(IntegrationError) as caught:
            fetcher(connector, fail).text(url)
        assert KEY not in str(caught.value) and caught.value.__cause__ is None
    alpha, news, public = seen
    assert KEY in str(alpha.url)
    assert KEY not in str(news.url) and news.headers["x-api-key"] == KEY
    assert KEY not in str(public.url) and KEY not in str(public.headers)
    assert KEY not in caplog.text


# Argumentos


def test_places() -> None:
    assert parse_place("Brasil") == Place()
    assert parse_place(" sp ") == Place("SP")
    assert parse_place("São João del-Rei/mg") == Place("MG", "São João del-Rei")
    assert plain("São João del-Rei") == plain("SAO JOAO DEL REI")
    for wrong in ("", "XX", "Campinas", "/SP", "../../x/SP", "Campinas/SP/BR"):
        with pytest.raises(ValueError):
            parse_place(wrong)


@pytest.mark.parametrize(
    "text",
    [
        "pessoa@exemplo.com",
        "123.456.789-09",
        "(11) 98765-4321",
        "https://exemplo.com",
        "api_key=abc123",
        "a",
        "x" * 101,
    ],
)
def test_searches_refuse_personal_data_and_secrets(text: str) -> None:
    with pytest.raises(ValueError):
        public_text(text)
    assert public_text("varejo  no Brasil 2026") == "varejo no Brasil 2026"


@pytest.mark.parametrize(
    ("connector", "arguments"),
    [
        ("ibge", {"indicator": "outro", "place": "Brasil", "periods": 1}),
        ("ibge", {"indicator": "populacao", "place": "Brasil", "periods": 99}),
        ("bcb", {"indicator": "dolar", "last": 0}),
        ("agencia_brasil", {"section": "../admin"}),
        ("alpha_vantage", {"symbol": "IBM&apikey=x"}),
        ("open_meteo", {"city": "SP", "days": 1}),
        ("newsapi", {"query": "varejo", "language": "pt", "days": 60}),
    ],
)
def test_bad_arguments_never_reach_the_source(connector: str, arguments: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        CONNECTORS[connector].arguments(**arguments)


# Conectores


def test_ibge_normalizes_periods_units_and_missing_values() -> None:
    monthly = read(
        "ibge",
        always(ibge({"202611": "0.36", "202610": ".."})),
        indicator="ipca_mensal",
        place="Brasil",
        periods=2,
    )
    assert monthly.data["values"] == [
        {"period": "2026-10", "value": None},
        {"period": "2026-11", "value": 0.36},
    ]
    assert monthly.warnings and monthly.raw[0]["resultados"]
    quarter = read(
        "ibge",
        always(ibge({"202603": "5.4"})),
        indicator="desemprego",
        place="SP",
        periods=1,
    )
    assert quarter.data["values"][0]["period"] == "2026-T3"
    assert "N3%5B35%5D" in quarter.source_url


def test_ibge_finds_the_city_and_converts_thousands() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "localidades/estados" in request.url.path:
            return httpx.Response(200, json=[{"id": 3509502, "nome": "Campinas"}])
        assert request.url.params["localidades"] == "N6[3509502]"
        return httpx.Response(200, json=ibge({"2023": "91968328"}, "Campinas (SP)"))

    result = read("ibge", handler, indicator="pib_anual", place="campinas/SP", periods=1)
    assert result.data["values"] == [{"period": "2023", "value": 91_968_328_000}]
    assert result.data["unit"] == "reais"
    for indicator, place in (("pib_anual", "Inexistente/SP"), ("desemprego", "Campinas/SP")):
        with pytest.raises(IntegrationError) as caught:
            read("ibge", handler, indicator=indicator, place=place, periods=1)
        assert not caught.value.fault


def test_selic_shows_changes_and_ignores_future_dates(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bcb, "today", lambda: date(2026, 12, 26))
    rows = [
        ("16/09/2026", "14.00"),
        ("17/09/2026", "13.75"),
        ("26/12/2026", "13.75"),
        ("27/01/2027", "13.75"),
    ]
    handler = always([{"data": day, "valor": value} for day, value in rows])
    result = read("bcb", handler, indicator="selic_meta", last=5)
    assert result.data["values"] == [{"date": "2026-09-17", "value": 13.75}]
    assert "2026-12-26" in result.warnings[-1]


def test_dollar_keeps_the_latest_values() -> None:
    rows = [{"data": f"{day}/12/2025", "valor": f"5.{day}"} for day in (21, 22, 23)]
    result = read("bcb", always(rows), indicator="dolar", last=2)
    assert [item["value"] for item in result.data["values"]] == [5.22, 5.23]


FEED = """<?xml version="1.0"?><rss><channel>
<item><title>Varejo cresce</title><link>https://agenciabrasil.ebc.com.br/economia/1</link>
<description>&lt;p&gt;Vendas &lt;b&gt;sobem&lt;/b&gt;, diz IBGE.&lt;/p&gt;</description>
<pubDate>Fri, 25 Dec 2026 17:05:00 -0300</pubDate></item>
<item><title>Link estranho</title><link>javascript:alert(1)</link>
<pubDate>Fri, 25 Dec 2026 18:05:00 -0300</pubDate></item>
</channel></rss>"""


def test_news_feed_becomes_plain_text_with_safe_links() -> None:
    result = read("agencia_brasil", always(FEED), section="economia")
    assert result.data["items"] == [
        {
            "title": "Varejo cresce",
            "summary": "Vendas sobem, diz IBGE.",
            "url": "https://agenciabrasil.ebc.com.br/economia/1",
            "published_at": "2026-12-25T17:05:00-03:00",
        }
    ]
    assert result.published_at and result.published_at.hour == 20


@pytest.mark.parametrize(
    "body",
    [
        "<html>manutenção",
        '<!DOCTYPE x [<!ENTITY a "aaaa">]><rss><channel><item>&a;</item></channel></rss>',
        "<rss><channel></channel></rss>",
    ],
)
def test_broken_or_hostile_feeds_are_refused(body: str) -> None:
    with pytest.raises(IntegrationError) as caught:
        read("agencia_brasil", always(body), section="economia")
    assert caught.value.code == "invalid_response"


def test_text_and_links_from_third_parties() -> None:
    assert clean("&lt;script&gt;x&lt;/script&gt; Oi\x00\u202e mundo") == "x Oi mundo"
    assert len(clean("palavra " * 200)) <= 280
    for bad in (None, "", "javascript:x", "//x.com", "https://a:b@x.com", "data:text/html,x"):
        assert web_address(bad) is None


def test_newsapi() -> None:
    article = {
        "source": {"name": "Jornal"},
        "title": "Juros",
        "description": "Resumo",
        "url": "https://jornal.example/juros",
        "publishedAt": "2026-12-24T10:00:00Z",
    }
    body = {"status": "ok", "totalResults": 1, "articles": [article]}
    result = read("newsapi", always(body), query="juros", language="pt", days=7)
    assert result.data["items"][0]["outlet"] == "Jornal"
    assert KEY not in result.source_url
    with pytest.raises(IntegrationError) as caught:
        read(
            "newsapi",
            always({"status": "ok", "totalResults": 0, "articles": []}),
            query="juros",
            language="pt",
            days=7,
        )
    assert not caught.value.fault


def test_alpha_vantage_prices_and_disguised_errors() -> None:
    session = {"4. close": "284.53", "5. volume": "0"}
    body = {
        "Meta Data": {"5. Time Zone": "US/Eastern"},
        "Time Series (Daily)": {"2020-01-02": session, "2020-01-01": session},
    }
    result = read("alpha_vantage", always(body), symbol="ibm")
    assert [item["date"] for item in result.data["prices"]] == ["2020-01-01", "2020-01-02"]
    assert len(result.warnings) == 3 and KEY not in result.source_url
    for message, code in (
        ({"Information": f"detected your API key as {KEY}: 25 requests"}, "rate_limited"),
        ({"Error Message": "the parameter apikey is invalid or missing"}, "unauthorized"),
        ({"Error Message": "Invalid API call"}, "not_found"),
    ):
        with pytest.raises(IntegrationError) as caught:
            read("alpha_vantage", always(message), symbol="IBM")
        assert caught.value.code == code and KEY not in caught.value.message


def test_weather_picks_the_city_of_the_right_state() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host.startswith("geocoding"):
            places = [("Bom Jesus", "Piauí", 1.0), ("Bom Jesus", "Goiás", 2.0)]
            keys = ("name", "admin1", "latitude", "longitude")
            return httpx.Response(
                200, json={"results": [dict(zip(keys, (*p, p[2]), strict=True)) for p in places]}
            )
        assert request.url.params["latitude"] == "2.0"
        names = request.url.params["daily"].split(",")
        daily = {"time": ["2026-12-26"], **{name: [1.5] for name in names}}
        return httpx.Response(200, json={"timezone": "America/Sao_Paulo", "daily": daily})

    result = read("open_meteo", handler, city="Bom Jesus/GO", days=1)
    assert result.data["days"][0]["rain_mm"] == 1.5
    with pytest.raises(IntegrationError):
        read("open_meteo", handler, city="Bom Jesus/RS", days=1)


# Vulnerabilidades


def _cve(number: int, score: float | None) -> dict[str, Any]:
    data = {"version": "3.1", "baseScore": score, "baseSeverity": "HIGH"}
    return {
        "cve": {
            "id": f"CVE-2026-{number:04d}",
            "published": "2026-12-01T10:00:00.000",
            "vulnStatus": "Analyzed",
            "descriptions": [{"lang": "es", "value": "x"}, {"lang": "en", "value": "A flaw"}],
            "metrics": {"cvssMetricV31": [{"cvssData": data}]} if score else {},
            "configurations": ["enorme"],
            "references": [],
        }
    }


def test_nvd_reads_the_newest_page_and_puts_the_worst_first() -> None:
    asked = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(dict(request.url.params))
        found = [_cve(1, 5.0), _cve(2, None), _cve(3, 9.8)]
        return httpx.Response(200, json={"totalResults": 45, "vulnerabilities": found})

    result = read("nvd", handler, search="postgresql", days=30)
    assert "startIndex" not in asked[0]
    assert asked[1]["startIndex"] == "25"
    items = result.data["vulnerabilities"]
    assert [item["score"] for item in items] == [9.8, 5.0, None]
    assert items[0]["description"] == "A flaw"
    assert "enorme" not in str(result.raw)
    assert any("Sem nota" in warning for warning in result.warnings)


def test_nvd_by_code_needs_no_period_and_a_product_does() -> None:
    body = {"totalResults": 1, "vulnerabilities": [_cve(1, 5.0)]}
    result = read("nvd", always(body), search="cve-2026-0001", days=0)
    assert result.source_url.endswith("CVE-2026-0001")
    with pytest.raises(ValidationError, match="informe days"):
        read("nvd", always(body), search="postgresql", days=0)
    with pytest.raises(IntegrationError, match="não tem vulnerabilidades"):
        read("nvd", always({"totalResults": 0, "vulnerabilities": []}), search="xyz", days=5)


# SEC


def _fact(start: str | None, end: str, value: int, **changes: Any) -> dict[str, Any]:
    fact = {"end": end, "val": value, "form": "10-K", "fp": "FY", "filed": "2026-01-01"}
    return {**fact, **({"start": start} if start else {}), **changes}


def test_sec_keeps_whole_years_and_the_latest_correction() -> None:
    facts = [
        _fact("2025-01-01", "2025-12-31", 90),
        _fact("2025-01-01", "2025-12-31", 100, filed="2026-06-01", form="10-K/A"),
        _fact("2025-10-01", "2025-12-31", 25),
        _fact("2024-01-01", "2024-12-31", 80, form="10-Q"),
    ]
    assert {end: fact["val"] for end, fact in sec_edgar.annual(facts).items()} == {
        "2025-12-31": 100
    }


def _sec(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path.endswith("company_tickers.json"):
        names = [(1, "ACMI", "Acme Inc."), (2, "ACMT", "Acme Tools"), (3, "ZED", "Zed Corp")]
        listed = {
            str(index): {"cik_str": cik, "ticker": ticker, "title": title}
            for index, (cik, ticker, title) in enumerate(names)
        }
        return httpx.Response(200, json=listed)
    if "submissions" in path:
        recent = {
            "form": ["4", "10-K"],
            "filingDate": ["2026-02-02", "2026-02-01"],
            "reportDate": ["", "2025-12-31"],
        }
        profile = {"name": "Zed Corp", "tickers": ["ZED"], "sicDescription": "Tools"}
        return httpx.Response(200, json={**profile, "filings": {"recent": recent}})
    if path.endswith(("/NetIncomeLoss.json", "/Assets.json")):
        start = "2025-01-01" if "Income" in path else None
        units = {"USD": [_fact(start, "2025-12-31", 7)]}
        return httpx.Response(200, json={"units": units})
    return httpx.Response(404)


def test_sec_builds_years_and_identifies_itself() -> None:
    agents = set()

    def handler(request: httpx.Request) -> httpx.Response:
        agents.add(request.headers["user-agent"])
        return _sec(request)

    result = read("sec_edgar", handler, company="zed")
    assert agents == {f"nexus-ai/0.1 {KEY}"}
    year = result.data["years"][0]
    assert (year["fiscal_year_end"], year["net_income"], year["assets"]) == ("2025-12-31", 7, 7)
    assert year["revenue"] is None
    assert [item["form"] for item in result.data["recent_filings"]] == ["10-K"]
    assert KEY not in str(result)


def test_sec_asks_for_the_code_when_the_name_is_ambiguous() -> None:
    assert read("sec_edgar", _sec, company="acme tools").data["company"]
    with pytest.raises(IntegrationError, match="não tem"):
        read("sec_edgar", _sec, company="Padaria")
    with pytest.raises(IntegrationError, match=r"mais de uma.*Acme Inc\., Acme Tools"):
        read("sec_edgar", _sec, company="Acme")


# Dados Abertos


def test_open_datasets_list_where_the_data_is() -> None:
    asked = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        item = {
            "title": "Energia",
            "nome": "energia-anual",
            "nomeOrganizacao": "ANEEL",
            "ultimaAtualizacaoDados": "01/12/2026",
            "isAtualizado": True,
        }
        return httpx.Response(200, json=[item] * 12)

    result = read("dados_abertos", handler, search="energia")
    assert asked[0].headers["chave-api-dados-abertos"] == KEY
    assert len(result.data["datasets"]) == 10
    assert result.data["datasets"][0]["url"].endswith("/energia-anual")
    with pytest.raises(IntegrationError, match="não tem conjuntos"):
        read("dados_abertos", always([]), search="nada disso")


# Páginas da web


PAGE = """<!doctype html><html lang="pt-BR"><head><title>Café &amp; Cia</title>
<meta name="description" content="Grãos"><meta name="viewport" content="x">
<meta name="ROBOTS" content="NoIndex, follow"><link rel="canonical" href="https://a.com/">
<script type="application/ld+json">{"a": 1}</script><script>segredo()</script></head>
<body><h1>Nossos <b>cafés</b></h1><p>Torra<br>média</p><img src="a"><img src="b" alt="">
<style>p{}</style></body></html>"""


def test_a_page_becomes_text_and_structure() -> None:
    page = parse(PAGE, "https://a.com/")
    assert (page["title"], page["language"]) == ("Café & Cia", "pt-BR")
    assert page["headings"] == [{"level": 1, "text": "Nossos cafés"}]
    assert page["noindex"] and page["viewport"] and page["structured_data"]
    assert (page["images"], page["images_without_alt"]) == (2, 1)
    assert page["text"] == "Nossos cafés\nTorra\nmédia"


@pytest.mark.parametrize(
    ("request_text", "url", "accepted"),
    [
        ("Audite https://www.exemplo.com.br/cafe.", "https://exemplo.com.br/cafe", True),
        ("Audite exemplo.com.br, por favor", "https://exemplo.com.br/", True),
        ("Audite (exemplo.com/a?b=1)", "https://exemplo.com/a?b=1", True),
        ("Audite exemplo.com.br", "https://exemplo.com.br/?dados=lucro", False),
        ("Audite exemplo.com.br", "https://exemplo.com.br.outro.com/", False),
        ("Audite exemplo.com.br", "https://outro.com/", False),
        ("Escreva para maria@exemplo.com", "https://exemplo.com/", False),
    ],
)
def test_only_pages_the_person_wrote_can_be_read(
    request_text: str, url: str, accepted: bool
) -> None:
    arguments = WebPageArguments(url=url)
    if accepted:
        arguments.check_request(request_text)
    else:
        with pytest.raises(ValueError, match="pedido da pessoa"):
            arguments.check_request(request_text)


@pytest.mark.parametrize(
    "url",
    [
        "ftp://exemplo.com/",
        "https://ana:senha@exemplo.com/",
        "https://exemplo.com:8000/",
        "https://exemplo.com/?api_key=abc123456",
        "https://",
    ],
)
def test_unsafe_page_addresses_are_refused(url: str) -> None:
    with pytest.raises(ValidationError):
        WebPageArguments(url=url)


def _resolves(monkeypatch: pytest.MonkeyPatch, **hosts: str) -> None:
    def lookup(host: str, *_: Any) -> list[Any]:
        return [(None, None, None, "", (hosts[host.split(".")[0]], 443))]

    monkeypatch.setattr("backend.integrations.http.socket.getaddrinfo", lookup)


@pytest.mark.parametrize(
    "address", ["127.0.0.1", "10.0.0.5", "192.168.0.1", "169.254.169.254", "100.64.0.1", "0.0.0.0"]
)
def test_a_public_name_cannot_reach_the_internal_network(
    monkeypatch: pytest.MonkeyPatch, address: str
) -> None:
    _resolves(monkeypatch, site=address)

    def unreachable(_: httpx.Request) -> httpx.Response:
        raise AssertionError("não deveria sair da NEXUS")

    with pytest.raises(IntegrationError, match="não é um site público"):
        read("web_page", unreachable, url="https://site.com/")


def test_the_connection_is_pinned_to_the_checked_address(monkeypatch: pytest.MonkeyPatch) -> None:
    _resolves(monkeypatch, site="93.184.215.14", www="93.184.215.15")
    asked = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append((request.url.host, request.headers["host"], request.extensions))
        if len(asked) == 1:
            return httpx.Response(301, headers={"location": "https://www.site.com/novo"})
        return httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})

    assert read("web_page", handler, url="https://site.com/").data["title"] == "Café & Cia"
    assert [item[:2] for item in asked] == [
        ("93.184.215.14", "site.com"),
        ("93.184.215.15", "www.site.com"),
    ]
    assert asked[1][2]["sni_hostname"] == "www.site.com"


@pytest.mark.parametrize(
    ("response", "code"),
    [
        (httpx.Response(302, headers={"location": "https://outro.com/"}), "redirected"),
        (httpx.Response(302, headers={"location": "http://site.com/"}), "blocked"),
        (httpx.Response(302, headers={"location": "/de-novo"}), "redirected"),
        (httpx.Response(200, headers={"content-type": "application/pdf"}), "unsupported"),
        (httpx.Response(200, text="<html></html>"), "not_found"),
        (httpx.Response(500), "unavailable"),
    ],
)
def test_page_problems_belong_to_the_page(
    monkeypatch: pytest.MonkeyPatch, response: httpx.Response, code: str
) -> None:
    _resolves(monkeypatch, site="93.184.215.14")
    with pytest.raises(IntegrationError) as error:
        read("web_page", lambda _: response, url="https://site.com/")
    # Um site fora do ar não pode pausar a leitura dos outros.
    assert (error.value.code, error.value.fault) == (code, False)
