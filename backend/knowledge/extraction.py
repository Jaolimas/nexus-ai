"""Transforma um arquivo em trechos de texto que lembram de onde vieram."""

import io
import re
import time
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import PurePath
from xml.etree import ElementTree

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from backend.core.errors import InvalidRequest
from backend.core.logging import REDACTED, redact

MAX_BYTES = 8 * 1024 * 1024
MAX_PAGES = 500
MAX_CHARACTERS = 1_500_000
FORMATS = {".pdf": "pdf", ".docx": "docx", ".md": "md", ".txt": "txt", ".csv": "csv"}

_MAX_SECONDS = 45
_MAX_XML_BYTES = 30 * 1024 * 1024
# Cabe com folga nos 512 tokens que o modelo de embeddings lê.
_CHUNK = 1200
_OVERLAP = 150
_WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


@dataclass(frozen=True)
class Section:
    text: str
    page: int | None = None
    title: str | None = None


@dataclass(frozen=True)
class Chunk:
    content: str
    page: int | None
    section: str | None


@dataclass(frozen=True)
class Extracted:
    media_type: str
    chunks: list[Chunk]
    masked: int


def extract(file_name: str, data: bytes) -> Extracted:
    media_type = FORMATS.get(PurePath(file_name).suffix.lower())
    if media_type is None:
        raise InvalidRequest("Envie um arquivo PDF, DOCX, MD, TXT ou CSV.")
    if len(data) > MAX_BYTES:
        raise InvalidRequest(f"O arquivo passa de {MAX_BYTES // 1024**2} MB.")
    if media_type == "pdf":
        sections = _pdf(data)
    elif media_type == "docx":
        sections = _docx(data)
    elif media_type == "md":
        sections = list(_markdown(_decode(data)))
    else:
        sections = [Section(_decode(data))]
    if sum(len(section.text) for section in sections) > MAX_CHARACTERS:
        raise InvalidRequest("O documento tem texto demais. Divida-o em partes.")
    chunks: list[Chunk] = []
    masked = 0
    for section in sections:
        clean, found = mask(section.text)
        title, in_title = mask(section.title) if section.title else (None, 0)
        masked += found + in_title
        chunks += [Chunk(text, section.page, title) for text in split(clean)]
    if not chunks:
        hint = " Um PDF escaneado precisa passar por OCR antes." if media_type == "pdf" else ""
        raise InvalidRequest(f"Não há texto para ler neste arquivo.{hint}")
    return Extracted(media_type, chunks, masked)


# Leitura de cada formato


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" not in text:
            return text
    raise InvalidRequest("O arquivo não parece ser texto.")


def _pdf(data: bytes) -> list[Section]:
    started = time.monotonic()
    sections = []
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise InvalidRequest("O PDF tem senha. Envie uma cópia sem ela.")
        if len(reader.pages) > MAX_PAGES:
            raise InvalidRequest(f"O PDF passa de {MAX_PAGES} páginas. Divida-o em partes.")
        for number, page in enumerate(reader.pages, start=1):
            if time.monotonic() - started > _MAX_SECONDS:
                raise InvalidRequest("O PDF é complexo demais para ler. Divida-o em partes.")
            sections.append(Section(page.extract_text(), page=number))
    except InvalidRequest:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
        raise InvalidRequest("Não consegui ler este PDF. Ele pode estar danificado.") from error
    return sections


def _docx(data: bytes) -> list[Section]:
    try:
        package = zipfile.ZipFile(io.BytesIO(data))
        with package, package.open("word/document.xml") as file:
            # Lê com limite: o tamanho declarado em um zip pode mentir.
            raw = file.read(_MAX_XML_BYTES + 1)
        if len(raw) > _MAX_XML_BYTES:
            raise InvalidRequest("O documento tem texto demais. Divida-o em partes.")
        if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
            raise InvalidRequest("O DOCX tem uma estrutura que não é aceita.")
        body = ElementTree.fromstring(raw)  # noqa: S314 - sem DTD nem entidades, conferido acima
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, NotImplementedError) as error:
        raise InvalidRequest("Não consegui ler este DOCX. Ele pode estar danificado.") from error
    sections: list[Section] = []
    title: str | None = None
    lines: list[str] = []
    for paragraph in body.iter(f"{_WORD}p"):
        text = "".join(
            "\t" if node.tag == f"{_WORD}tab" else node.text or ""
            for node in paragraph.iter()
            if node.tag in (f"{_WORD}t", f"{_WORD}tab")
        )
        style = paragraph.find(f"{_WORD}pPr/{_WORD}pStyle")
        name = style.get(f"{_WORD}val", "") if style is not None else ""
        if text.strip() and re.match(r"(?i)(heading|t[ií]tulo|title)", name):
            sections.append(Section("\n".join(lines), title=title))
            title, lines = text.strip()[:200], []
        else:
            lines.append(text)
    return [*sections, Section("\n".join(lines), title=title)]


def _markdown(text: str) -> Iterator[Section]:
    title: str | None = None
    lines: list[str] = []
    fenced = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        heading = None if fenced else re.match(r"#{1,6}\s+(.+?)\s*#*$", line)
        if heading:
            yield Section("\n".join(lines), title=title)
            title, lines = heading[1][:200], []
        else:
            lines.append(line)
    yield Section("\n".join(lines), title=title)


# Divisão


def split(text: str) -> list[str]:
    """Corta em parágrafos e, se preciso, em frases, repetindo o fim do trecho anterior."""
    text = re.sub(r"[ \t\xa0]+", " ", text.replace("\x00", "").replace("\r\n", "\n"))
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    chunks: list[str] = []
    current = ""
    for piece in _pieces(text):
        if current and len(current) + len(piece) > _CHUNK:
            chunks.append(current.strip())
            tail = current[-_OVERLAP:]
            current = tail[tail.find(" ") + 1 :] if " " in tail else ""
        current += piece
    if current.strip():
        chunks.append(current.strip())
    return chunks


def _pieces(text: str) -> Iterator[str]:
    room = _CHUNK - _OVERLAP
    for paragraph in re.split(r"(?<=\n)", text):
        if len(paragraph) <= room:
            yield paragraph
            continue
        for sentence in re.split(r"(?<=[.!?;])(?= )", paragraph):
            for start in range(0, len(sentence), room):
                yield sentence[start : start + room]


# Dados sensíveis

_CPF = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")


def mask(text: str) -> tuple[str, int]:
    """Troca senhas, chaves, CPFs e cartões por um marcador. Devolve quantos encontrou."""
    before = text.count(REDACTED)
    text = str(redact(text))
    text = _CARD.sub(lambda match: REDACTED if _is_card(match[0]) else match[0], text)
    text = _CPF.sub(lambda match: REDACTED if _is_cpf(match[0]) else match[0], text)
    return text, text.count(REDACTED) - before


def _digits(text: str) -> list[int]:
    return [int(character) for character in text if character.isdigit()]


def _is_card(text: str) -> bool:
    digits = _digits(text)
    if len(set(digits)) == 1:
        return False
    total = sum(
        digit if index % 2 == 0 else sum(divmod(digit * 2, 10))
        for index, digit in enumerate(reversed(digits))
    )
    # As bandeiras de cartão começam com 2 a 6.
    return total % 10 == 0 and digits[0] in (2, 3, 4, 5, 6)


def _is_cpf(text: str) -> bool:
    digits = _digits(text)
    if len(set(digits)) == 1:
        return False
    return all(
        digits[size] == sum(d * (size + 1 - i) for i, d in enumerate(digits[:size])) * 10 % 11 % 10
        for size in (9, 10)
    )
