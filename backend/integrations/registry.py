"""Conectores instalados. Acrescentar uma fonte é escrever o módulo e incluí-lo aqui."""

from backend.integrations.connectors import (
    agencia_brasil,
    alpha_vantage,
    bcb,
    dados_abertos,
    ibge,
    newsapi,
    nvd,
    open_meteo,
    sec_edgar,
    web_page,
)
from backend.integrations.contracts import Connector

CONNECTORS: dict[str, Connector] = {
    module.CONNECTOR.id: module.CONNECTOR
    for module in (
        *(ibge, bcb, dados_abertos, agencia_brasil, newsapi),
        *(alpha_vantage, sec_edgar, open_meteo, nvd, web_page),
    )
}
