"""Partes comuns das fontes de notícias. O texto vem de terceiros: é dado, nunca instrução."""

import html
import re
from datetime import UTC, datetime
from urllib.parse import urlsplit

_TAG = re.compile(r"<[^>]*>")
_SUMMARY = 280


def clean(text: str | None, limit: int = _SUMMARY) -> str:
    # Duas passagens: a descrição de um feed costuma ser HTML escapado dentro de XML.
    value = html.unescape(_TAG.sub(" ", html.unescape(text or "")))
    value = "".join(c if c.isprintable() else " " for c in value)
    # Tirar uma tag no meio da frase deixa um espaço antes da pontuação.
    value = re.sub(r"\s+([,.;:!?])", r"\1", " ".join(value.split()))
    return value if len(value) <= limit else value[: limit - 1].rstrip() + "…"


def web_address(url: str | None, host: str | None = None) -> str | None:
    """Só endereços da web, para um link recebido não virar `javascript:` na tela."""
    try:
        parts = urlsplit((url or "").strip())
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
        return None
    if host and (parts.hostname != host or parts.scheme != "https"):
        return None
    return parts.geturl()[:500]


def newest(dates: list[datetime]) -> datetime | None:
    return max(dates).astimezone(UTC) if dates else None
