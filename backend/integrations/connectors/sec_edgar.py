"""Demonstrações entregues à SEC por empresas com ações nos Estados Unidos.

A SEC recusa programas que não se identificam com um contato. Por isso a consulta só existe depois
que alguém informa um e-mail em SEC_CONTACT_EMAIL.
"""

import re
from datetime import date
from typing import Any

from pydantic import field_validator

from backend.integrations.contracts import (
    Arguments,
    Connector,
    Fetch,
    IntegrationError,
    Limit,
    Reading,
    not_found,
    public_text,
)

_DATA = "https://data.sec.gov"
_YEARS = 4
_FORMS = ("10-K", "10-Q", "8-K", "20-F", "40-F", "6-K", "DEF 14A")
# Cada linha aceita mais de um nome, porque as normas mudaram: vale o mais recente.
_FACTS: dict[str, tuple[str, ...]] = {
    "revenue": ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues"),
    "operating_income": ("OperatingIncomeLoss",),
    "net_income": ("NetIncomeLoss",),
    "operating_cash_flow": ("NetCashProvidedByUsedInOperatingActivities",),
    "assets": ("Assets",),
    "liabilities": ("Liabilities",),
    "equity": ("StockholdersEquity",),
}


class SecArguments(Arguments):
    company: str

    @field_validator("company")
    @classmethod
    def public(cls, value: str) -> str:
        return public_text(value)


def _plain(name: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", name.casefold()).split())


def _company(fetch: Fetch, wanted: str) -> int:
    listed = list(fetch.json("https://www.sec.gov/files/company_tickers.json").values())
    for item in listed:
        if item["ticker"].casefold() == wanted.casefold():
            return int(item["cik_str"])
    start = _plain(wanted)
    found: dict[int, str] = {
        int(item["cik_str"]): item["title"]
        for item in listed
        if f"{_plain(item['title'])} ".startswith(f"{start} ")
    }
    if not found:
        raise not_found(
            f"A SEC não tem {wanted}. Só há empresas com ações nos Estados Unidos; use o código."
        )
    if len(found) > 1:
        names = ", ".join(list(found.values())[:5])
        raise not_found(f"Há mais de uma empresa com esse nome: {names}. Use o código da ação.")
    return next(iter(found))


def annual(facts: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """O valor de cada ano fiscal, pela entrega mais recente, que traz as correções."""
    years: dict[str, dict[str, Any]] = {}
    for fact in sorted(facts, key=lambda item: item["filed"]):
        if not fact["form"].startswith("10-K") or fact["fp"] != "FY":
            continue
        if "start" in fact:
            days = (date.fromisoformat(fact["end"]) - date.fromisoformat(fact["start"])).days
            # O relatório anual também traz trimestres.
            if not 340 <= days <= 380:
                continue
        years[fact["end"]] = fact
    return years


def read(arguments: SecArguments, fetch: Fetch) -> Reading:
    number = _company(fetch, arguments.company)
    profile = fetch.json(f"{_DATA}/submissions/CIK{number:010d}.json")
    values: dict[str, dict[str, Any]] = {}
    raw: dict[str, Any] = {}
    for line, names in _FACTS.items():
        best: dict[str, dict[str, Any]] = {}
        for name in names:
            try:
                answer = fetch.json(
                    f"{_DATA}/api/xbrl/companyconcept/CIK{number:010d}/us-gaap/{name}.json"
                )
            except IntegrationError as error:
                if error.fault:
                    raise
                continue
            found = annual(answer["units"].get("USD", []))
            if max(found, default="") > max(best, default=""):
                best = found
        values[line] = best
        raw[line] = sorted(best.values(), key=lambda item: item["end"])[-_YEARS:]
    # O fim do ano fiscal vem dos resultados; o balanço traz também datas de trimestres.
    ends = sorted(set(values["net_income"]) | set(values["revenue"]))[-_YEARS:]
    recent = profile["filings"]["recent"]
    filings = [
        {"form": form, "filed_at": filed, "period": period or None}
        for form, filed, period in zip(
            recent["form"], recent["filingDate"], recent["reportDate"], strict=True
        )
        if form in _FORMS
    ][:6]
    warnings = ["Valores em dólares, como a empresa declarou, por ano fiscal dela."]
    if not ends:
        warnings.append("Esta empresa não entrega relatórios no formato anual dos EUA (10-K).")
    elif any(end not in found for end in ends for found in values.values()):
        warnings.append("A empresa não declarou todas as linhas com os nomes consultados.")
    return Reading(
        data={
            "company": profile["name"],
            "tickers": profile["tickers"],
            "industry": profile["sicDescription"],
            "currency": "USD",
            "years": [
                {
                    "fiscal_year_end": end,
                    **{line: found.get(end, {}).get("val") for line, found in values.items()},
                }
                for end in ends
            ],
            "recent_filings": filings,
        },
        raw={"cik": number, "name": profile["name"], "facts": raw, "filings": filings},
        source_url=f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={number:010d}",
        warnings=warnings,
    )


CONNECTOR = Connector(
    id="sec_edgar",
    version=1,
    name="SEC EDGAR",
    provides="Demonstrações anuais de empresas com ações nos Estados Unidos",
    tool="company_filings",
    tool_label="Consultar demonstrações na SEC",
    tool_description=(
        "Receita, lucro, caixa e balanço dos últimos 4 anos, como a empresa declarou à SEC, e os "
        "documentos recentes. `company`: o código da ação, como AAPL, ou o nome. Só empresas "
        "listadas nos Estados Unidos."
    ),
    arguments=SecArguments,
    read=read,
    probe=SecArguments(company="AAPL"),
    hosts=("www.sec.gov", "data.sec.gov"),
    cache_seconds=24 * 3600,
    # A SEC aceita 10 pedidos por segundo. Uma consulta faz cerca de dez, um de cada vez.
    limits=(Limit(6, 60),),
    attribution="Fonte: SEC EDGAR",
    terms="Dados públicos e gratuitos. A SEC exige um e-mail de contato em cada consulta.",
    terms_url="https://www.sec.gov/os/accessing-edgar-data",
    key_setting="sec_contact_email",
    key_header="User-Agent",
    key_prefix="nexus-ai/0.1 ",
    key_label="um e-mail de contato",
)
