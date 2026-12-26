"""Vulnerabilidades conhecidas, na base NVD do governo dos Estados Unidos. Não exige chave."""

import re
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import field_validator, model_validator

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

_API = "https://services.nvd.nist.gov/rest/json/cves/2.0"
_CVE = re.compile(r"CVE-\d{4}-\d{4,}", re.I)
_PAGE = 20
_SHOWN = 10
# Da versão mais nova da nota para a mais antiga.
_SCORES = ("cvssMetricV40", "cvssMetricV31", "cvssMetricV30", "cvssMetricV2")


class NvdArguments(Arguments):
    search: str
    days: int

    @field_validator("search")
    @classmethod
    def public(cls, value: str) -> str:
        value = value.strip()
        return value.upper() if _CVE.fullmatch(value) else public_text(value)

    @field_validator("days")
    @classmethod
    def accepted_period(cls, value: int) -> int:
        return within(value, 0, 120)

    @model_validator(mode="after")
    def period_needed(self) -> "NvdArguments":
        if not _CVE.fullmatch(self.search) and self.days == 0:
            raise ValueError("para pesquisar um produto, informe days de 1 a 120")
        return self


def _item(found: dict[str, Any]) -> dict[str, Any]:
    metric: dict[str, Any] = next(
        (found["metrics"][name][0] for name in _SCORES if found["metrics"].get(name)), {}
    )
    score = metric.get("cvssData", {})
    return {
        "id": found["id"],
        "description": next(
            (item["value"][:600] for item in found["descriptions"] if item["lang"] == "en"), ""
        ),
        "score": score.get("baseScore"),
        "severity": score.get("baseSeverity") or metric.get("baseSeverity"),
        "score_version": score.get("version"),
        "published_at": found["published"][:10],
        "status": found["vulnStatus"],
        # A lista da CISA diz que alguém já usou a falha em um ataque real.
        "known_exploited_since": found.get("cisaExploitAdd"),
        "url": f"https://nvd.nist.gov/vuln/detail/{found['id']}",
    }


def read(arguments: NvdArguments, fetch: Fetch) -> Reading:
    params: dict[str, str]
    if _CVE.fullmatch(arguments.search):
        params = {"cveId": arguments.search}
    else:
        now = datetime.now(UTC)
        params = {
            "keywordSearch": arguments.search,
            "pubStartDate": (now - timedelta(days=arguments.days)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "pubEndDate": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "resultsPerPage": str(_PAGE),
        }
    raw = fetch.json(_API, params)
    total = raw["totalResults"]
    if total > _PAGE:
        # As mais antigas vêm primeiro: as novas estão no fim.
        raw = fetch.json(_API, {**params, "startIndex": str(total - _PAGE)})
    items = [_item(entry["cve"]) for entry in raw["vulnerabilities"]]
    if not items:
        raise not_found(
            f"A NVD não tem vulnerabilidades de {arguments.search} publicadas no período."
        )
    items.sort(key=lambda item: item["score"] or -1, reverse=True)
    warnings = ["A busca é por texto: confira se o produto e a versão são os seus."]
    if total > _SHOWN:
        warnings.append(f"São {total} no período; aqui estão as mais graves entre as recentes.")
    if any(item["score"] is None for item in items[:_SHOWN]):
        warnings.append("Há itens ainda sem nota. Sem nota não quer dizer sem gravidade.")
    return Reading(
        data={"search": arguments.search, "total": total, "vulnerabilities": items[:_SHOWN]},
        # As configurações afetadas somam centenas de quilobytes e podem ser vistas no endereço.
        raw=[
            {key: value for key, value in entry["cve"].items() if key != "configurations"}
            for entry in raw["vulnerabilities"]
        ],
        source_url=items[0]["url"] if "cveId" in params else "https://nvd.nist.gov/vuln/search",
        warnings=warnings if "cveId" not in params else [],
    )


CONNECTOR = Connector(
    id="nvd",
    version=1,
    name="NVD",
    provides="Vulnerabilidades conhecidas em programas, com a gravidade",
    tool="known_vulnerabilities",
    tool_label="Consultar vulnerabilidades",
    tool_description=(
        "Falhas de segurança conhecidas na base NVD. `search`: um produto em inglês, como "
        "postgresql, com `days` de 1 a 120; ou um código, como CVE-2021-44228, com `days` 0."
    ),
    arguments=NvdArguments,
    read=read,
    probe=NvdArguments(search="CVE-2021-44228", days=0),
    hosts=("services.nvd.nist.gov",),
    cache_seconds=6 * 3600,
    # Sem chave, a NVD aceita 5 pedidos a cada 30 segundos, e uma consulta pode fazer dois.
    limits=(Limit(2, 30),),
    attribution="Este produto usa a API da NVD, mas não é endossado nem certificado pela NVD",
    terms="Dados públicos e gratuitos. A NVD exige o aviso acima.",
    terms_url="https://nvd.nist.gov/developers/terms-of-use",
    timeout_seconds=25,
)
