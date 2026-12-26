"""Confere trechos citados. Uma fonte pode ser texto livre ou a resposta JSON de uma consulta."""

import json
from collections.abc import Iterator
from datetime import date
from typing import Any

from backend.skills.library.text import comparable

# Um trecho curto demais aparece em qualquer texto e não prova nada.
SHORTEST_QUOTE = 12


def _values(node: Any) -> Iterator[str]:
    if isinstance(node, dict):
        for item in node.values():
            yield from _values(item)
    elif isinstance(node, list):
        for item in node:
            yield from _values(item)
    elif node is not None:
        yield str(node)


def plain_text(source: str) -> str:
    """O texto que uma pessoa leria, sem as marcas de escape do JSON."""
    try:
        node = json.loads(source)
    except ValueError:
        return source
    return "\n".join(_values(node)) if isinstance(node, dict | list) else source


def quoted(quote: str | None, source: str) -> bool:
    wanted = comparable(quote or "")
    return len(wanted) >= SHORTEST_QUOTE and wanted in comparable(plain_text(source))


def day(text: str | None) -> date | None:
    """Datas em ISO, com ou sem hora. Nulo quando não dá para ler."""
    try:
        return date.fromisoformat((text or "").strip()[:10])
    except ValueError:
        return None
