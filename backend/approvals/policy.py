"""O que cada ação exige, qual é o risco dela e o que nunca é permitido. Agentes não mudam isto."""

import hashlib
import json
import re
from collections.abc import Collection
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from backend.approvals.contracts import RISKS, ProposedAction, Risk
from backend.core.logging import REDACTED, redact

MAX_RECIPIENTS = 5
_MANY_RECIPIENTS = 3
RAISED_BY_AGENT = "O próprio agente avaliou o risco como maior que o normal."
FROM_CONFIDENTIAL = "O agente leu documentos confidenciais para escrever isto."


@dataclass(frozen=True)
class ActionSpec:
    label: str
    risk: Risk
    # Escrita aqui, e não pelo agente: a pessoa decide com base nela.
    consequence: str
    max_content: int = 0
    guidance: str = ""


EXECUTABLE: dict[str, ActionSpec] = {
    "save_file": ActionSpec(
        label="Salvar arquivo",
        risk="low",
        consequence=(
            "Um arquivo novo é criado na pasta de exportação deste computador. "
            "Um arquivo que já existe nunca é substituído."
        ),
        max_content=60_000,
        guidance=(
            'save_file: salva um documento. "destination" é só o nome do arquivo, terminado em '
            '.md, .txt ou .csv; "content" é o texto completo.'
        ),
    ),
    "send_message": ActionSpec(
        label="Enviar mensagem ao canal",
        risk="medium",
        consequence=(
            "Todas as pessoas do canal leem a mensagem. A NEXUS não consegue apagá-la depois."
        ),
        max_content=1900,
        guidance=(
            'send_message: publica no canal da equipe. "destination" fica vazio, porque o canal é '
            'fixo; "content" é a mensagem, com até 1.900 caracteres.'
        ),
    ),
    "send_email": ActionSpec(
        label="Enviar e-mail",
        risk="medium",
        consequence="O e-mail sai em nome da empresa e não pode ser desfeito.",
        max_content=20_000,
        guidance=(
            'send_email: envia um e-mail de texto simples. "destination" tem até '
            f"{MAX_RECIPIENTS} endereços separados por vírgula, copiados do pedido da pessoa; se "
            'ela não informou, deixe vazio, que ela preenche. "subject" e "content" vão completos.'
        ),
    ),
}

CRITICAL: dict[str, ActionSpec] = {
    kind: ActionSpec(
        label=label,
        risk="critical",
        consequence="A NEXUS não executa este tipo de ação, mesmo com aprovação.",
    )
    for kind, label in (
        ("payment", "Pagamento ou transferência"),
        ("legal_commitment", "Compromisso jurídico"),
        ("irreversible_deletion", "Exclusão irreversível"),
        ("security_change", "Mudança de segurança"),
    )
}

SPECS = EXECUTABLE | CRITICAL

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_FILE = re.compile(r"\w[\w .()-]{0,90}\.(?:md|txt|csv)")
# Nomes que o Windows trata como dispositivos, com qualquer extensão.
_DEVICE = re.compile(r"(?:con|prn|aux|nul|com\d|lpt\d)\s*(?:\..*)?", re.I)
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
_PERSONAL = re.compile(
    r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|\b(?:\d{4}[ -]?){3}\d{4}\b|(?i:\bcpf\D{0,5}\d{11}\b)"
)


@dataclass(frozen=True)
class Assessment:
    risk: Risk
    reasons: list[str]
    # Preenchido quando a ação não pode nem ser aprovada.
    blocked: str | None = None


def clean(action: ProposedAction) -> ProposedAction:
    """Confere e normaliza o que será executado. Lança ValueError dizendo o que corrigir."""
    title = " ".join(_CONTROL.sub("", action.description).split())
    if not title:
        raise ValueError("a ação precisa de uma descrição")
    action = action.model_copy(
        update={"description": title[:300], "reason": _CONTROL.sub("", action.reason).strip()}
    )
    spec = EXECUTABLE.get(action.type)
    if spec is None:
        return action.model_copy(update={"destination": "", "subject": "", "content": ""})
    content = _CONTROL.sub("", action.content.replace("\r\n", "\n")).strip()
    if not 1 <= len(content) <= spec.max_content:
        raise ValueError(f"{action.type}: content deve ter de 1 a {spec.max_content} caracteres")
    destination, subject = action.destination.strip(), ""
    if action.type == "save_file":
        if not _FILE.fullmatch(destination) or _DEVICE.fullmatch(destination):
            raise ValueError(
                "save_file: destination deve ser só um nome de arquivo .md, .txt ou .csv"
            )
    elif action.type == "send_message":
        destination = ""
    else:
        addresses = [item.strip() for item in re.split(r"[,;]", destination) if item.strip()]
        addresses = list(dict.fromkeys(item.lower() for item in addresses))
        if len(addresses) > MAX_RECIPIENTS:
            raise ValueError(f"send_email: use até {MAX_RECIPIENTS} destinatários")
        if invalid := [item for item in addresses if not _EMAIL.fullmatch(item)]:
            raise ValueError(f"send_email: endereço inválido: {invalid[0][:80]}")
        destination = ", ".join(addresses)
        subject = action.subject.strip()
        if not 1 <= len(subject) <= 150 or "\n" in subject or "\t" in subject:
            raise ValueError("send_email: subject deve ter de 1 a 150 caracteres, em uma linha")
    return action.model_copy(
        update={"destination": destination, "subject": subject, "content": content}
    )


def check_proposal(action: ProposedAction, allowed: Collection[str], request: str) -> None:
    """O que o agente pode propor, e para quem.

    O destinatário precisa ter sido escrito pela pessoa. Assim, um texto malicioso em uma notícia
    não consegue escolher para onde uma mensagem vai.
    """
    if action.type in EXECUTABLE and action.type not in allowed:
        raise ValueError(f"você não pode propor {action.type}; use other para descrever a ação")
    clean_action = clean(action)
    if action.type == "send_email" and clean_action.destination:
        known = {item.lower() for item in _EMAIL.findall(request)}
        for address in clean_action.destination.split(", "):
            if address not in known:
                raise ValueError(
                    f"{address} não está no pedido da pessoa; deixe destination vazio para ela "
                    "preencher"
                )


def assess(action: ProposedAction, *, confidential: bool = False) -> Assessment:
    if action.type in CRITICAL:
        return Assessment("critical", [], CRITICAL[action.type].consequence)
    base = EXECUTABLE[action.type].risk
    fields = [action.subject, action.content]
    # O resultado de uma missão chega aqui com os segredos já trocados pela marca.
    if redact(fields) != fields or any(REDACTED in field for field in fields):
        return Assessment(
            "critical", [], "O conteúdo parece ter uma senha ou chave, que foi removida daqui."
        )
    risk, reasons = base, []
    # O agente pode aumentar o risco, nunca diminuir.
    if RISKS.index(action.risk) > RISKS.index(base):
        risk = "high" if action.risk == "critical" else action.risk
        reasons.append(RAISED_BY_AGENT)
    if action.type != "save_file":
        if confidential:
            risk = "high"
            reasons.append(FROM_CONFIDENTIAL)
        if _PERSONAL.search(f"{action.subject}\n{action.content}"):
            risk = "high"
            reasons.append("O texto parece ter CPF ou número de cartão.")
        if action.destination.count(",") >= _MANY_RECIPIENTS:
            risk = "high"
            reasons.append("Vai para mais de três pessoas.")
    return Assessment(risk, reasons)


def without_secrets(action: ProposedAction) -> ProposedAction:
    return ProposedAction.model_validate(redact(action.model_dump()))


def payload_hash(organization_id: UUID, action_type: str, payload: dict[str, Any]) -> str:
    """Impressão digital do que será executado. Qualquer mudança gera outra."""
    canonical = json.dumps(
        {"organization": str(organization_id), "type": action_type, "payload": payload},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def instructions(allowed: Collection[str]) -> list[str]:
    """O trecho das instruções de um agente sobre ações."""
    lines = [EXECUTABLE[name].guidance for name in allowed]
    lines.append(
        f"{', '.join(CRITICAL)}: a NEXUS nunca executa. Use só se o pedido exigir uma dessas "
        'ações, com "destination", "subject" e "content" vazios.'
    )
    lines.append(
        "other: algo que uma pessoa terá de fazer por conta própria, com os mesmos campos vazios."
    )
    return lines
