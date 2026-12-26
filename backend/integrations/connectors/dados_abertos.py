"""Catálogo do Portal Brasileiro de Dados Abertos. Encontra conjuntos de dados; não os baixa."""

from pydantic import field_validator

from backend.integrations.contracts import (
    Arguments,
    Connector,
    Fetch,
    Limit,
    Reading,
    not_found,
    public_text,
)

_API = "https://dados.gov.br/dados/api/publico/conjuntos-dados"
_SHOWN = 10


class DadosAbertosArguments(Arguments):
    search: str

    @field_validator("search")
    @classmethod
    def public(cls, value: str) -> str:
        return public_text(value)


def read(arguments: DadosAbertosArguments, fetch: Fetch) -> Reading:
    raw = fetch.json(
        _API, {"nomeConjuntoDados": arguments.search, "isPrivado": "false", "pagina": "1"}
    )
    if not raw:
        raise not_found(f"O portal não tem conjuntos de dados com o nome {arguments.search}.")
    items = [
        {
            "title": item["title"],
            "organization": item.get("nomeOrganizacao"),
            "data_updated_at": item.get("ultimaAtualizacaoDados"),
            "up_to_date": item.get("isAtualizado"),
            "url": f"https://dados.gov.br/dados/conjuntos-dados/{item['nome']}",
        }
        for item in raw[:_SHOWN]
    ]
    warnings = ["São conjuntos de dados, não os números. Abra o endereço para ver os arquivos."]
    if len(raw) > _SHOWN:
        warnings.append("Há mais resultados. Use um termo mais específico.")
    return Reading(
        data={"search": arguments.search, "datasets": items},
        raw=raw,
        source_url="https://dados.gov.br/dados/conjuntos-dados",
        warnings=warnings,
    )


CONNECTOR = Connector(
    id="dados_abertos",
    version=1,
    name="Dados Abertos",
    provides="Catálogo de dados públicos do governo federal",
    tool="open_datasets",
    tool_label="Procurar dados abertos",
    tool_description=(
        "Encontra conjuntos de dados do governo brasileiro pelo nome, com o órgão e a data de "
        "atualização. Mostra onde os dados estão, não os números."
    ),
    arguments=DadosAbertosArguments,
    read=read,
    probe=DadosAbertosArguments(search="energia"),
    hosts=("dados.gov.br",),
    cache_seconds=24 * 3600,
    # O portal não publica um limite. Este é nosso.
    limits=(Limit(20, 60),),
    attribution="Fonte: Portal Brasileiro de Dados Abertos",
    terms="Dados públicos e gratuitos. A chave é criada na página Minha Conta.",
    terms_url="https://dados.gov.br/swagger-ui/index.html",
    key_setting="dados_abertos_api_key",
    key_header="chave-api-dados-abertos",
)
