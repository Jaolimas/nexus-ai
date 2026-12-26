"""Contrato neutro com modelos de linguagem. O domínio não conhece nenhum provedor."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, Protocol

Effort = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class UserMessage:
    text: str


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    output: str


@dataclass(frozen=True)
class ModelTurn:
    """Resposta anterior do modelo, no formato do provedor. Deve ser devolvida intacta."""

    items: list[dict[str, Any]]


Message = UserMessage | ToolResult | ModelTurn


@dataclass(frozen=True)
class ToolCall:
    call_id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class TokenUsage:
    """`input_tokens` inclui os tokens lidos do cache e gravados nele."""

    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    cache_write_tokens: int = 0
    reasoning_tokens: int = 0
    # Preenchido quando o próprio provedor calcula o custo da chamada.
    reported_cost: Decimal | None = None


@dataclass(frozen=True)
class ModelRequest:
    model: str
    instructions: str
    messages: Sequence[Message]
    tools: Sequence[ToolSpec]
    allow_tools: bool
    output_schema: dict[str, Any]
    effort: Effort
    max_output_tokens: int
    timeout_seconds: float
    # Quanto esta chamada pode gastar, para adaptadores que repetem por conta própria.
    max_cost_usd: Decimal | None = None


@dataclass(frozen=True)
class ModelResponse:
    turn: ModelTurn
    usage: TokenUsage
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    refusal: str | None = None
    truncated: bool = False
    # O provedor não conseguiu seguir o formato; a resposta deve ser descartada.
    malformed: bool = False


class ModelError(Exception):
    """Falha do provedor, com código estável e mensagem segura para mostrar."""

    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


class ModelProvider(Protocol):
    name: str

    def generate(self, request: ModelRequest) -> ModelResponse: ...
