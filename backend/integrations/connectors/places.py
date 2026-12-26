"""Lugares do Brasil como as pessoas escrevem: "Brasil", "SP" ou "Campinas/SP"."""

import re
import unicodedata
from dataclasses import dataclass

# Sigla: (código do IBGE, nome).
STATES = {
    "RO": (11, "Rondônia"),
    "AC": (12, "Acre"),
    "AM": (13, "Amazonas"),
    "RR": (14, "Roraima"),
    "PA": (15, "Pará"),
    "AP": (16, "Amapá"),
    "TO": (17, "Tocantins"),
    "MA": (21, "Maranhão"),
    "PI": (22, "Piauí"),
    "CE": (23, "Ceará"),
    "RN": (24, "Rio Grande do Norte"),
    "PB": (25, "Paraíba"),
    "PE": (26, "Pernambuco"),
    "AL": (27, "Alagoas"),
    "SE": (28, "Sergipe"),
    "BA": (29, "Bahia"),
    "MG": (31, "Minas Gerais"),
    "ES": (32, "Espírito Santo"),
    "RJ": (33, "Rio de Janeiro"),
    "SP": (35, "São Paulo"),
    "PR": (41, "Paraná"),
    "SC": (42, "Santa Catarina"),
    "RS": (43, "Rio Grande do Sul"),
    "MS": (50, "Mato Grosso do Sul"),
    "MT": (51, "Mato Grosso"),
    "GO": (52, "Goiás"),
    "DF": (53, "Distrito Federal"),
}
_CITY = re.compile(r"[^\W\d_](?:[^\W\d_]|[' \-]){1,59}")


@dataclass(frozen=True)
class Place:
    state: str | None = None
    city: str | None = None


def plain(name: str) -> str:
    """Compara nomes sem depender de acento, hífen ou maiúscula."""
    letters = unicodedata.normalize("NFKD", name.casefold())
    return " ".join(re.findall(r"[a-z]+", "".join(c for c in letters if c.isascii())))


def parse_place(value: str) -> Place:
    value = " ".join(value.split())
    if plain(value) == "brasil":
        return Place()
    city, separator, state = value.rpartition("/")
    city, state = city.strip(), state.strip().upper()
    if state not in STATES or (separator and not _CITY.fullmatch(city)):
        raise ValueError('use "Brasil", a sigla do estado, como "SP", ou "Campinas/SP"')
    return Place(state, city or None)
