"""A ação que um agente propõe. Ele descreve; só o código, depois de uma pessoa aprovar, executa."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

Risk = Literal["low", "medium", "high", "critical"]
RISKS: tuple[Risk, ...] = ("low", "medium", "high", "critical")

# O que a NEXUS sabe executar depois de aprovado.
ExecutableType = Literal["save_file", "send_message", "send_email"]
# O que nunca é executado, nem com aprovação. O registro serve para a pessoa saber que foi pedido.
CriticalType = Literal["payment", "legal_commitment", "irreversible_deletion", "security_change"]
# "other" é algo que cabe a uma pessoa fazer: fica só no relatório.
ActionType = Literal[ExecutableType, CriticalType, "other"]


class ProposedAction(BaseModel):
    """Campos iguais para todos os tipos: o provedor só aceita schemas simples."""

    model_config = ConfigDict(extra="forbid")

    type: ActionType
    description: str
    reason: str
    risk: Risk
    destination: str
    subject: str
    content: str
