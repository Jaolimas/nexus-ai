"""Contratos de saída dos agentes.

Os modelos geram o JSON Schema enviado ao provedor, que só aceita um subconjunto: todo campo é
obrigatório e limites numéricos ficam em validadores, fora do schema.
"""

from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, field_validator

from backend.approvals.contracts import ProposedAction
from backend.approvals.policy import check_proposal

REQUEST_SOURCE = "pedido"
MAX_ACTIONS = 5


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Finding(StrictModel):
    statement: str
    kind: Literal["fact", "inference", "hypothesis"]
    sources: list[str]


class Recommendation(StrictModel):
    action: str
    rationale: str
    priority: Literal["high", "medium", "low"]
    owner_code: str | None


class ExecutiveBrief(StrictModel):
    findings: list[Finding]
    recommendations: list[Recommendation]


class AgentOutput(StrictModel):
    status: Literal["completed", "needs_review", "blocked"]
    summary: str
    structured_result: ExecutiveBrief
    proposed_actions: list[ProposedAction]
    confidence: float
    limitations: list[str]

    @field_validator("summary")
    @classmethod
    def summary_has_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("o resumo está vazio")
        return value

    @field_validator("confidence")
    @classmethod
    def confidence_is_a_fraction(cls, value: float) -> float:
        if not 0 <= value <= 1:
            raise ValueError("a confiança deve ficar entre 0 e 1")
        return value

    def check_sources(self, valid: set[str]) -> None:
        """Impede fatos sem origem e referências a consultas que não aconteceram."""
        for finding in self.structured_result.findings:
            if unknown := set(finding.sources) - valid:
                raise ValueError(f"fontes inexistentes: {', '.join(sorted(unknown))}")
            if finding.kind == "fact" and not finding.sources:
                raise ValueError(f"fato sem fonte: {finding.statement[:80]}")

    def check_premises(self, premises: set[str]) -> None:
        """Uma conta feita sobre um número suposto não vira fato por ter sido bem calculada."""
        for finding in self.structured_result.findings:
            if finding.kind == "fact" and set(finding.sources) <= premises:
                raise ValueError(
                    f"depende de números sem fonte e não pode ser fact: {finding.statement[:80]}"
                )

    def check_actions(self, allowed: Collection[str], request: str) -> None:
        """Só propõe o que o cargo pode, e para quem a pessoa escreveu no pedido."""
        if len(self.proposed_actions) > MAX_ACTIONS:
            raise ValueError(f"proponha até {MAX_ACTIONS} ações")
        for action in self.proposed_actions:
            check_proposal(action, allowed, request)


class RunOutput(Protocol):
    """O que o runtime precisa saber de qualquer resposta aceita."""

    @property
    def status(self) -> Literal["completed", "needs_review", "blocked"]: ...

    def model_dump(self, *, mode: str = ...) -> dict[str, Any]: ...


@dataclass(frozen=True)
class Contract:
    """Formato exigido do modelo e a validação que ele precisa passar.

    `parse` recebe o texto e as fontes existentes, e lança ValueError com o que corrigir.
    """

    schema: dict[str, Any]
    parse: Callable[[str, set[str]], RunOutput]


def _parse_brief(text: str, sources: set[str]) -> AgentOutput:
    output = AgentOutput.model_validate_json(text)
    output.check_sources(sources)
    return output


BRIEF = Contract(AgentOutput.model_json_schema(), _parse_brief)
