import ast
import re
from collections.abc import Iterator
from typing import Annotated, Literal

from pydantic import AfterValidator

from backend.skills.contracts import (
    SkillContext,
    SkillModel,
    SkillOutput,
    Sources,
    Text,
)
from backend.skills.library.evidence import plain_text

Severity = Literal["high", "medium", "low"]
Language = Literal["python", "javascript", "typescript", "sql", "other"]

_ORDER: tuple[Severity, ...] = ("high", "medium", "low")
_LONG_FUNCTION = 60
_MANY_ARGUMENTS = 7
_COMPLEX = 10

_LINES: tuple[tuple[str, Severity, str], ...] = (
    (
        r"(?i)(?:password|passwd|senha|secret|token|api_?key)\w*\s*[:=]\s*[\"'][^\"'\s]{8,}[\"']",
        "high",
        "Parece haver um segredo escrito no código. Use variável de ambiente e troque a chave.",
    ),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY", "high", "Há uma chave privada no código."),
    (r"(?<![\w.])(?:eval|exec)\s*\(", "high", "Executa texto como código."),
    (r"shell\s*=\s*True", "high", "Chama o shell: uma entrada pode virar comando."),
    (
        r"(?i)(?:f[\"'].*\b(?:select|insert|update|delete)\b.*\{|"
        r"[\"'`].*\b(?:select|insert|update|delete)\b.*(?:[\"'`]\s*\+|\$\{))",
        "high",
        "Monta SQL juntando texto. Use parâmetros.",
    ),
    (r"verify\s*=\s*False|rejectUnauthorized\s*:\s*false", "high", "Desliga a conferência de TLS."),
    (r"dangerouslySetInnerHTML|\.innerHTML\s*=", "medium", "Insere HTML sem tratamento."),
    (r"\bpickle\.loads?\(|yaml\.load\((?!.*Safe)", "medium", "Lê dados de forma insegura."),
    (r"@ts-ignore|\bas any\b|:\s*any\b", "low", "Desliga a conferência de tipos."),
    (r"\b(?:TODO|FIXME|HACK)\b", "low", "Há uma pendência anotada."),
)


def _code(value: str) -> str:
    if not 1 <= len(value.strip()) <= 40_000:
        raise ValueError("envie de 1 a 40000 caracteres de código")
    return value


class Input(SkillModel):
    sources: Sources
    file: Text
    language: Language
    code: Annotated[str, AfterValidator(_code)]


class Finding(SkillModel):
    line: int
    severity: Severity
    message: str


class Output(SkillOutput):
    file: str
    lines: int
    parsed: bool
    findings: list[Finding]
    high: int


def run(data: Input, context: SkillContext) -> Output:
    findings = [
        Finding(line=number, severity=severity, message=message)
        for number, line in enumerate(data.code.splitlines(), start=1)
        for pattern, severity, message in _LINES
        # Uma linha enorme é código gerado, e deixaria as expressões lentas.
        if len(line) <= 500 and re.search(pattern, line)
    ]
    parsed = False
    if data.language == "python":
        try:
            findings += _python(ast.parse(data.code))
            parsed = True
        except (SyntaxError, ValueError, RecursionError) as error:
            line = getattr(error, "lineno", None) or 1
            findings.append(Finding(line=line, severity="high", message="O código não compila."))
    findings.sort(key=lambda item: (_ORDER.index(item.severity), item.line))
    notes = [
        "Procura padrões conhecidos. Não executa o código nem confirma que ele faz o que promete."
    ]
    if not parsed:
        notes.append("Sem análise de estrutura: ela só existe para Python que compila.")
    known = " ".join(" ".join(plain_text(context.text(ref)) for ref in data.sources).split())
    if " ".join(data.code.split()) not in known:
        notes.append("O código analisado não é cópia exata do que está nas fontes.")
    return Output(
        file=data.file,
        lines=len(data.code.splitlines()),
        parsed=parsed,
        findings=findings,
        high=sum(item.severity == "high" for item in findings),
        notes=notes,
    )


def _python(tree: ast.AST) -> Iterator[Finding]:
    branches = (ast.If, ast.For, ast.While, ast.ExceptHandler, ast.BoolOp, ast.IfExp)
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            if node.type is None:
                yield Finding(line=node.lineno, severity="medium", message="Captura qualquer erro.")
            if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                yield Finding(
                    line=node.lineno, severity="medium", message="Ignora o erro em silêncio."
                )
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        size = (node.end_lineno or node.lineno) - node.lineno + 1
        arguments = len(node.args.posonlyargs + node.args.args + node.args.kwonlyargs)
        paths = 1 + sum(isinstance(item, branches) for item in ast.walk(node))
        defaults = [*node.args.defaults, *node.args.kw_defaults]
        problems: list[tuple[bool, Severity, str]] = [
            (
                any(isinstance(item, ast.List | ast.Dict | ast.Set) for item in defaults),
                "medium",
                f"{node.name}: valor padrão mutável é dividido entre as chamadas.",
            ),
            (size > _LONG_FUNCTION, "low", f"{node.name}: função longa, com {size} linhas."),
            (arguments >= _MANY_ARGUMENTS, "low", f"{node.name}: recebe {arguments} argumentos."),
            (paths > _COMPLEX, "medium", f"{node.name}: muitos caminhos ({paths}); divida."),
        ]
        for found, severity, message in problems:
            if found:
                yield Finding(line=node.lineno, severity=severity, message=message)
