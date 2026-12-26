import json
import logging
from collections.abc import Sequence
from typing import Any, cast

import anthropic
import httpx2
from anthropic.types import Message as ClaudeMessage
from anthropic.types import MessageParam, ToolChoiceParam, ToolParam

from backend.ai.ports import (
    Message,
    ModelError,
    ModelRequest,
    ModelResponse,
    ModelTurn,
    TokenUsage,
    ToolCall,
    ToolResult,
    UserMessage,
)

logger = logging.getLogger(__name__)


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, *, http_client: httpx2.Client | None = None) -> None:
        # Novas tentativas ficam com o runtime, que conhece prazo e orçamento.
        self._client = anthropic.Anthropic(api_key=api_key, max_retries=0, http_client=http_client)

    def generate(self, request: ModelRequest) -> ModelResponse:
        tools: list[ToolParam] = [
            {
                "name": tool.name,
                "description": tool.description,
                "input_schema": tool.parameters,
                "strict": True,
            }
            for tool in request.tools
        ]
        choice: ToolChoiceParam = {"type": "auto"} if request.allow_tools else {"type": "none"}
        try:
            message = self._client.messages.create(
                model=request.model,
                system=request.instructions,
                messages=_to_messages(request.messages),
                tools=tools,
                tool_choice=choice,
                output_config={
                    "effort": request.effort,
                    "format": {"type": "json_schema", "schema": request.output_schema},
                },
                max_tokens=request.max_output_tokens,
                # Cada volta reenvia a conversa inteira; o cache barateia a parte repetida.
                cache_control={"type": "ephemeral"},
                timeout=request.timeout_seconds,
            )
        except anthropic.AnthropicError as error:
            raise _translate(error) from error
        return _to_response(message)


def _to_messages(messages: Sequence[Message]) -> list[MessageParam]:
    result: list[dict[str, Any]] = []
    for message in messages:
        match message:
            case ModelTurn(items):
                result.append({"role": "assistant", "content": items})
                continue
            case UserMessage(text):
                block = {"type": "text", "text": text}
            case ToolResult(call_id, output):
                block = {"type": "tool_result", "tool_use_id": call_id, "content": output}
        # Todos os resultados de uma mesma volta precisam ir em uma única mensagem.
        if result and result[-1]["role"] == "user":
            result[-1]["content"].append(block)
        else:
            result.append({"role": "user", "content": [block]})
    return cast(list[MessageParam], result)


def _to_response(message: ClaudeMessage) -> ModelResponse:
    # Comparado como texto: a API pode devolver motivos que o SDK instalado ainda não lista.
    stop = str(message.stop_reason)
    refusal: str | None = None
    if stop == "refusal":
        details = message.stop_details
        refusal = (details.explanation if details else None) or ""
    text = ""
    calls: list[ToolCall] = []
    for block in message.content:
        if block.type == "text":
            text = block.text
        elif block.type == "tool_use" and stop == "tool_use":
            calls.append(ToolCall(block.id, block.name, json.dumps(block.input)))
    usage = message.usage
    cached = usage.cache_read_input_tokens or 0
    written = usage.cache_creation_input_tokens or 0
    details_out = usage.output_tokens_details
    return ModelResponse(
        turn=ModelTurn([block.to_dict(mode="json") for block in message.content]),
        usage=TokenUsage(
            input_tokens=usage.input_tokens + cached + written,
            output_tokens=usage.output_tokens,
            cached_tokens=cached,
            cache_write_tokens=written,
            reasoning_tokens=details_out.thinking_tokens if details_out else 0,
        ),
        text=text,
        tool_calls=calls,
        refusal=refusal,
        truncated=stop in ("max_tokens", "model_context_window_exceeded"),
        malformed=stop == "schema_enforcement_failed",
    )


def _translate(error: anthropic.AnthropicError) -> ModelError:
    # A mensagem original pode repetir parte da chave ou do pedido; não vai para a tela.
    logger.warning(
        "anthropic_request_failed",
        extra={"error_type": type(error).__name__, "detail": str(error)[:500]},
    )
    if isinstance(error, anthropic.APIStatusError) and (
        error.status_code == 402 or "credit balance is too low" in str(error)
    ):
        return ModelError(
            "provider_quota",
            "A conta da API do Claude está sem crédito. Veja Billing em platform.claude.com.",
        )
    match error:
        case anthropic.APITimeoutError():
            return ModelError("provider_timeout", "O Claude não respondeu dentro do prazo.")
        case anthropic.APIConnectionError():
            return ModelError(
                "provider_unreachable", "Não foi possível contatar o Claude.", retryable=True
            )
        case anthropic.AuthenticationError():
            return ModelError(
                "provider_auth", "O Claude recusou a chave. Confira ANTHROPIC_API_KEY no .env."
            )
        case anthropic.PermissionDeniedError() | anthropic.NotFoundError():
            return ModelError(
                "model_unavailable",
                "Sua conta não tem acesso a este modelo. Confira AI_MODEL no .env.",
            )
        case anthropic.RateLimitError():
            return ModelError(
                "provider_rate_limit",
                "O Claude limitou as chamadas. Tente de novo em instantes.",
                retryable=True,
            )
        case anthropic.APIStatusError() if error.status_code >= 500:
            return ModelError("provider_error", "O Claude está com instabilidade.", retryable=True)
        case _:
            return ModelError("provider_rejected", "O Claude recusou o formato do pedido.")
