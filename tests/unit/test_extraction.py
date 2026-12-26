import io
import zipfile

import pytest
from pypdf import PdfWriter

from backend.core.errors import InvalidRequest
from backend.knowledge.extraction import MAX_BYTES, extract, mask, split

_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def docx(body: str, prefix: str = "") -> bytes:
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as package:
        package.writestr(
            "word/document.xml",
            f'<?xml version="1.0"?>{prefix}<w:document {_NS}><w:body>{body}</w:body></w:document>',
        )
    return file.getvalue()


def pdf(*pages: str) -> bytes:
    """Um PDF mínimo com uma linha de texto por página."""
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(len(pages)))
    font = 3 + 2 * len(pages)
    objects = [
        "<</Type/Catalog/Pages 2 0 R>>",
        f"<</Type/Pages/Kids[{kids}]/Count {len(pages)}>>",
    ]
    for index, text in enumerate(pages):
        stream = f"BT /F1 12 Tf 72 700 Td ({text}) Tj ET"
        objects.append(
            f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents {4 + 2 * index} 0 R"
            f"/Resources<</Font<</F1 {font} 0 R>>>>>>"
        )
        objects.append(f"<</Length {len(stream)}>>stream\n{stream}\nendstream")
    objects.append("<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>")
    data, offsets = "%PDF-1.4\n", []
    for number, item in enumerate(objects, start=1):
        offsets.append(len(data))
        data += f"{number} 0 obj{item}endobj\n"
    start = len(data)
    data += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    data += "".join(f"{offset:010} 00000 n \n" for offset in offsets)
    data += f"trailer<</Size {len(objects) + 1}/Root 1 0 R>>\nstartxref\n{start}\n%%EOF"
    return data.encode("latin-1")


def test_pdf_passages_know_their_page() -> None:
    chunks = extract("Contrato.PDF", pdf("Prazo de doze meses.", "Multa de dez por cento.")).chunks
    assert [(item.page, item.content) for item in chunks] == [
        (1, "Prazo de doze meses."),
        (2, "Multa de dez por cento."),
    ]


def test_docx_and_markdown_passages_know_their_section() -> None:
    body = (
        '<w:p><w:pPr><w:pStyle w:val="Ttulo1"/></w:pPr><w:r><w:t>x</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Férias</w:t></w:r></w:p>'
        "<w:p><w:r><w:t>Trinta </w:t></w:r><w:r><w:t>dias.</w:t></w:r></w:p>"
    )
    word = extract("rh.docx", docx(body)).chunks
    assert (word[-1].section, word[-1].content) == ("Férias", "Trinta dias.")
    text = "Início\n# Férias\nTrinta dias.\n```\n# não é título\n```\n"
    marked = extract("rh.md", text.encode()).chunks
    assert [item.section for item in marked] == [None, "Férias"]
    assert "# não é título" in marked[1].content


def test_old_windows_text_is_read() -> None:
    assert extract("a.txt", "Política de férias".encode("cp1252")).chunks[0].content == (
        "Política de férias"
    )


@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("planilha.xlsx", b"x", "PDF, DOCX"),
        ("a.txt", b"  \n ", "Não há texto"),
        ("a.txt", b"\x00\x01\x02", "não parece ser texto"),
        ("a.txt", b"a" * (MAX_BYTES + 1), "passa de 8 MB"),
        ("a.pdf", b"isto nao e um pdf", "danificado"),
        ("a.docx", b"isto nao e um docx", "danificado"),
        ("a.docx", docx("", '<!DOCTYPE x [<!ENTITY a "b">]>'), "não é aceita"),
        ("a.docx", docx("<w:p><w:r><w:t>" + "a" * 31_000_000 + "</w:t></w:r></w:p>"), "demais"),
        ("a.txt", b"palavra " * 200_000, "demais"),
    ],
    ids=["formato", "vazio", "binario", "grande", "pdf", "docx", "dtd", "bomba", "longo"],
)
def test_bad_files_are_refused_with_a_reason(name: str, data: bytes, message: str) -> None:
    with pytest.raises(InvalidRequest, match=message):
        extract(name, data)


def test_scanned_and_locked_pdfs_say_what_to_do() -> None:
    for locked, message in ((False, "OCR"), (True, "senha")):
        writer, file = PdfWriter(), io.BytesIO()
        writer.add_blank_page(100, 100)
        if locked:
            writer.encrypt("segredo", algorithm="RC4-128")
        writer.write(file)
        with pytest.raises(InvalidRequest, match=message):
            extract("a.pdf", file.getvalue())


def test_split_keeps_everything_within_the_model_limit() -> None:
    words = [f"palavra{number}" for number in range(2000)]
    for text in (" ".join(words), ". ".join(words), "\n".join(words)):
        parts = split(text)
        assert max(map(len, parts)) <= 1200
        assert all(any(word in part for part in parts) for word in words)


def test_sensitive_data_is_masked_before_storage() -> None:
    text = "CPF 529.982.247-25, cartão 4111 1111 1111 1111, chave sk-ant-api03-" + "a" * 40
    clean, found = mask(text)
    assert found == 3
    assert not any(part in clean for part in ("529", "4111", "sk-ant"))
    harmless = "Pedido 123.456.789-00, protocolo 1234567890123, total 1.234.567,89"
    assert mask(harmless) == (harmless, 0)
