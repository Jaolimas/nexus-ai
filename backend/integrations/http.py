"""Cliente HTTP dos conectores: só GET, só HTTPS, só nos endereços declarados, sem redirecionar.

A exceção é a leitura de páginas públicas (`any_public_host`). Ela aceita qualquer site, mas nunca
um endereço interno, e só segue redirecionamentos dentro do mesmo site.
"""

import ipaddress
import json
import logging
import socket
import time
from typing import Any, overload
from urllib.parse import urljoin, urlsplit

import httpx2 as httpx

from backend.integrations.contracts import (
    Connector,
    IntegrationError,
    invalid_response,
    not_found,
)

_MAX_BYTES = 3_000_000
_MAX_REDIRECTS = 3
# O cliente registra cada endereço em INFO, e o endereço pode levar a chave.
logging.getLogger("httpx2").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)


def public_address(host: str) -> str:
    """O IP a que a conexão será presa. Recusa redes internas, mesmo atrás de um nome público.

    Só IPv4: evita as formas de IPv6 que escondem um endereço interno.
    """
    try:
        found = socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise not_found(f"O site {host} não foi encontrado.") from None
    addresses = [ipaddress.ip_address(item[4][0]) for item in found]
    if not addresses or any(not item.is_global or item.is_multicast for item in addresses):
        raise IntegrationError("blocked", "Este endereço não é um site público.", fault=False)
    return str(addresses[0])


def same_site(one: str | None, other: str | None) -> bool:
    return (one or "").removeprefix("www.") == (other or "").removeprefix("www.")


class HttpFetch:
    def __init__(
        self, connector: Connector, key: str | None, transport: httpx.BaseTransport | None = None
    ) -> None:
        self._connector = connector
        self._key = key
        self._transport = transport

    def json(self, url: str, params: dict[str, str] | None = None) -> Any:
        try:
            return json.loads(self._get(url, params))
        except ValueError as error:
            raise invalid_response(self._connector.name) from error

    def text(self, url: str, params: dict[str, str] | None = None) -> str:
        body = self._get(url, params)
        try:
            return body.decode("utf-8")
        except UnicodeDecodeError:
            return body.decode("cp1252", errors="replace")

    def _get(self, url: str, params: dict[str, str] | None) -> bytes:
        connector = self._connector
        address = urlsplit(url)
        if address.scheme != "https" or address.hostname is None:
            raise ValueError(f"{connector.id}: endereço fora da lista permitida")
        headers = {"User-Agent": "nexus-ai/0.1", "Accept-Encoding": "gzip"}
        if connector.any_public_host:
            return self._get_page(url, headers)
        if address.hostname not in connector.hosts:
            raise ValueError(f"{connector.id}: endereço fora da lista permitida")
        query = dict(params or {})
        if self._key and connector.key_header:
            headers[connector.key_header] = connector.key_prefix + self._key
        if self._key and connector.key_param:
            query[connector.key_param] = self._key
        return self._send(url, headers, query or None)

    def _get_page(self, url: str, headers: dict[str, str]) -> bytes:
        start = urlsplit(url).hostname
        for _ in range(_MAX_REDIRECTS + 1):
            address = urlsplit(url)
            if address.scheme != "https" or address.port not in (None, 443):
                raise IntegrationError("blocked", "Só páginas https podem ser lidas.", fault=False)
            if not address.hostname or not same_site(address.hostname, start):
                raise IntegrationError(
                    "redirected", f"A página leva a outro site: {address.hostname}.", fault=False
                )
            # A conexão vai para o IP já conferido, e o certificado é validado pelo nome. Assim o
            # nome não pode passar a apontar para dentro da rede entre a conferência e o acesso.
            pinned = httpx.URL(url).copy_with(host=public_address(address.hostname))
            answer = self._send(
                str(pinned), {**headers, "Host": address.hostname}, None, page=address.hostname
            )
            if isinstance(answer, bytes):
                return answer
            url = urljoin(url, answer)
        raise IntegrationError("redirected", "A página redireciona vezes demais.", fault=False)

    @overload
    def _send(self, url: str, headers: dict[str, str], query: dict[str, str] | None) -> bytes: ...

    @overload
    def _send(
        self, url: str, headers: dict[str, str], query: dict[str, str] | None, *, page: str
    ) -> bytes | str: ...

    def _send(
        self,
        url: str,
        headers: dict[str, str],
        query: dict[str, str] | None,
        *,
        page: str | None = None,
    ) -> bytes | str:
        """O corpo da resposta ou, ao ler uma página, o endereço para onde ela redireciona."""
        connector = self._connector
        try:
            with (
                httpx.Client(
                    timeout=connector.timeout_seconds,
                    follow_redirects=False,
                    transport=self._transport,
                ) as client,
                client.stream(
                    "GET",
                    url,
                    params=query,
                    headers=headers,
                    extensions={"sni_hostname": page} if page else None,
                ) as response,
            ):
                if page and response.has_redirect_location:
                    return str(response.headers["location"])
                self._check(response.status_code)
                kind = response.headers.get("content-type", "text/html")
                if page and not kind.startswith(("text/html", "text/plain", "application/xhtml")):
                    raise IntegrationError(
                        "unsupported", "O endereço não leva a uma página de texto.", fault=False
                    )
                body = bytearray()
                deadline = time.monotonic() + 2 * connector.timeout_seconds
                for chunk in response.iter_bytes():
                    body += chunk
                    # O limite do cliente vale por leitura; este vale para a resposta inteira.
                    if time.monotonic() > deadline:
                        raise httpx.ReadTimeout("resposta lenta demais")
                    if len(body) > _MAX_BYTES:
                        raise IntegrationError(
                            "too_large", f"{connector.name} respondeu com dados demais."
                        )
                return bytes(body)
        except httpx.TimeoutException:
            # `from None`: a exceção original traz o endereço, que pode levar a chave.
            raise IntegrationError(
                "timeout", f"{connector.name} demorou demais para responder.", retry=True
            ) from None
        except httpx.HTTPError:
            raise IntegrationError(
                "unavailable", f"Não foi possível conectar a {connector.name}.", retry=True
            ) from None

    def _check(self, status: int) -> None:
        name = self._connector.name
        if status == 200:
            return
        if status in (401, 403):
            variable = self._connector.key_variable
            hint = f" Confira {variable} no .env." if variable else ""
            raise IntegrationError("unauthorized", f"{name} recusou o acesso.{hint}")
        if status == 404:
            raise IntegrationError(
                "not_found", f"{name} não tem dados para esta consulta.", fault=False
            )
        if status == 429:
            raise IntegrationError("rate_limited", f"{name} pediu para reduzir as consultas.")
        raise IntegrationError("unavailable", f"{name} está com problemas agora.", retry=True)
