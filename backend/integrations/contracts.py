"""O que todo conector declara e devolve. Conectores só leem; nenhum altera nada fora da NEXUS."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict

from backend.core.errors import AppError
from backend.core.logging import redact


class IntegrationError(AppError):
    """`fault` separa a fonte com problema de uma pergunta sem resposta, como uma cidade errada."""

    status_code = 502

    def __init__(self, code: str, message: str, *, fault: bool = True, retry: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.fault = fault
        if not fault:
            self.status_code = 409
        self.retry = retry


def not_found(message: str) -> IntegrationError:
    return IntegrationError("not_found", message, fault=False)


def invalid_response(name: str) -> IntegrationError:
    return IntegrationError("invalid_response", f"{name} respondeu em um formato inesperado.")


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    def check_request(self, request: str) -> None:
        """Confere a consulta com o pedido que a pessoa escreveu. ValueError recusa."""


class Fetch(Protocol):
    """Faz um GET em um dos endereços do conector e devolve o corpo já lido."""

    def json(self, url: str, params: dict[str, str] | None = None) -> Any: ...

    def text(self, url: str, params: dict[str, str] | None = None) -> str: ...


@dataclass(frozen=True)
class Reading:
    # Já normalizado: datas ISO, unidades explícitas, números como número.
    data: Any
    # Resposta original, guardada para conferência. Nunca contém a chave.
    raw: Any
    # Endereço que uma pessoa pode abrir para conferir, sem credenciais.
    source_url: str
    published_at: datetime | None = None
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Limit:
    calls: int
    window_seconds: int


@dataclass(frozen=True)
class Connector:
    id: str
    # Mudar o formato de `data` exige aumentar a versão, para o cache antigo não ser usado.
    version: int
    name: str
    provides: str
    # A ferramenta que os agentes enxergam.
    tool: str
    tool_label: str
    tool_description: str
    arguments: type[Arguments]
    read: Callable[[Any, Fetch], Reading]
    # Consulta pequena usada em "Testar conexão".
    probe: Arguments
    hosts: tuple[str, ...]
    cache_seconds: int
    limits: tuple[Limit, ...]
    attribution: str
    terms: str
    terms_url: str
    # Atributo de Settings com a chave, e se ela vai em um cabeçalho ou em um parâmetro.
    key_setting: str | None = None
    key_header: str | None = None
    key_param: str | None = None
    # Texto fixo antes da chave, quando a fonte pede um formato próprio.
    key_prefix: str = ""
    # O que a variável guarda, para as mensagens de quem configura.
    key_label: str = "uma chave"
    # Lê qualquer site público em vez de `hosts`. O cliente HTTP recusa endereços internos.
    any_public_host: bool = False
    timeout_seconds: int = 12
    # Só fontes públicas por enquanto. Outra classe exige separar os registros por organização.
    data_classification: Literal["public"] = "public"

    @property
    def key_variable(self) -> str | None:
        return self.key_setting.upper() if self.key_setting else None


_PRIVATE = re.compile(r"@|https?:|www\.|\d[\d.\-/ ()]{7,}\d", re.I)


def public_text(value: str) -> str:
    """Um termo de pesquisa sai da NEXUS. Recusa o que parece dado pessoal, endereço ou segredo."""
    value = " ".join(value.split())
    if not 2 <= len(value) <= 100:
        raise ValueError("use de 2 a 100 caracteres")
    if _PRIVATE.search(value) or redact(value) != value:
        raise ValueError("pesquise só termos públicos, sem e-mails, documentos, telefones ou links")
    return value


def within(value: int, low: int, high: int) -> int:
    if not low <= value <= high:
        raise ValueError(f"use de {low} a {high}")
    return value
