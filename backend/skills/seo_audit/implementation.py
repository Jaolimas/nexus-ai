import json
from typing import Annotated, Any, Literal

from backend.skills.contracts import (
    SkillContext,
    SkillError,
    SkillModel,
    SkillOutput,
    Text,
    size,
)
from backend.skills.library.text import comparable

Status = Literal["ok", "warning", "problem"]


class Input(SkillModel):
    # A consulta que leu a página, como R1.
    sources: Annotated[list[Text], size(1, 1)]
    keyword: str | None


class Check(SkillModel):
    name: str
    status: Status
    detail: str


class Output(SkillOutput):
    url: str
    checks: list[Check]
    problems: int
    warnings: int


def run(data: Input, context: SkillContext) -> Output:
    page = _page(context.text(data.sources[0]))
    title, description = page["title"] or "", page["description"] or ""
    headings = [item["text"] for item in page["headings"] if item["level"] == 1]
    checks = [
        _length("Título", title, 10, 60),
        _length("Descrição", description, 50, 160),
        Check(
            name="Título principal (H1)",
            status="ok" if len(headings) == 1 else "warning" if headings else "problem",
            detail=f"A página tem {len(headings)}. O ideal é um.",
        ),
        _present(
            "Pode ser indexada",
            not page["noindex"],
            "problem",
            "Nada impede os buscadores.",
            "A página pede para não aparecer nas buscas (noindex).",
        ),
        _present(
            "Endereço canônico",
            page["canonical"],
            "warning",
            "Declarado.",
            "Não declarado; cópias da página podem competir entre si.",
        ),
        _present("Idioma", page["language"], "warning", "Declarado.", "Não declarado em html."),
        _present(
            "Celular",
            page["viewport"],
            "problem",
            "A página se adapta à largura da tela.",
            "Falta a marca viewport: no celular, a página aparece reduzida.",
        ),
        Check(
            name="Imagens com descrição",
            status="warning" if page["images_without_alt"] else "ok",
            detail=f"{page['images_without_alt']} de {page['images']} sem texto alternativo.",
        ),
        Check(
            name="Quantidade de texto",
            status="ok" if page["words"] >= 300 else "warning",
            detail=f"{page['words']} palavras. Menos de 300 costuma ser pouco para um artigo.",
        ),
        _present(
            "Dados estruturados",
            page["structured_data"],
            "warning",
            "Presentes.",
            "Ausentes. São opcionais, mas ajudam os buscadores a entender a página.",
        ),
    ]
    if data.keyword and (wanted := comparable(data.keyword)):
        places = {"título": title, "H1": " ".join(headings), "descrição": description}
        missing = [name for name, text in places.items() if wanted not in comparable(text)]
        checks.append(
            Check(
                name="Palavra-chave",
                status="warning" if missing else "ok",
                detail=f"Falta em: {', '.join(missing)}." if missing else "No título, H1 e resumo.",
            )
        )
    return Output(
        url=page["url"],
        checks=checks,
        problems=sum(check.status == "problem" for check in checks),
        warnings=sum(check.status == "warning" for check in checks),
        notes=[
            "Lê o HTML entregue pelo servidor. O que a página monta com JavaScript não aparece.",
            "Não mede posição nas buscas, tráfego, links externos nem velocidade.",
        ],
    )


def _page(text: str) -> dict[str, Any]:
    try:
        page: dict[str, Any] = json.loads(text)["data"]
        if {"title", "headings", "viewport", "words", "images_without_alt"} <= set(page):
            return page
    except (ValueError, KeyError, TypeError):
        pass
    raise SkillError("insufficient_data", "Esta fonte não é a leitura de uma página da web.")


def _length(name: str, text: str, low: int, high: int) -> Check:
    status: Status = "ok" if low <= len(text) <= high else "warning" if text else "problem"
    detail = f"{len(text)} caracteres. O recomendado é de {low} a {high}." if text else "Ausente."
    return Check(name=name, status=status, detail=detail)


def _present(name: str, found: object, otherwise: Status, good: str, bad: str) -> Check:
    return Check(name=name, status="ok" if found else otherwise, detail=good if found else bad)
