"""Provedor roteirizado, só para testes: devolve respostas prontas e guarda os pedidos."""

import json
from collections.abc import Callable
from typing import Any

from backend.ai.ports import (
    ModelError,
    ModelRequest,
    ModelResponse,
    ModelTurn,
    TokenUsage,
    ToolCall,
)

Reply = ModelResponse | ModelError | Callable[[ModelRequest], ModelResponse]
USAGE = TokenUsage(input_tokens=1000, output_tokens=500)


class ScriptedProvider:
    name = "scripted"

    def __init__(self) -> None:
        self.replies: list[Reply] = []
        self.requests: list[ModelRequest] = []

    def generate(self, request: ModelRequest) -> ModelResponse:
        # Copia a lista: o runtime continua acrescentando mensagens a ela.
        self.requests.append(ModelRequest(**{**vars(request), "messages": list(request.messages)}))
        reply = self.replies.pop(0)
        if isinstance(reply, ModelError):
            raise reply
        return reply(request) if callable(reply) else reply


def calls(*tools: tuple[str, dict[str, Any]], usage: TokenUsage = USAGE) -> ModelResponse:
    tool_calls = [
        ToolCall(f"call_{index}", name, json.dumps(arguments))
        for index, (name, arguments) in enumerate(tools)
    ]
    return ModelResponse(ModelTurn([{"type": "function_call"}]), usage, tool_calls=tool_calls)


def answer(
    summary: str = "Resumo do trabalho.",
    *,
    status: str = "completed",
    findings: list[dict[str, Any]] | None = None,
    usage: TokenUsage = USAGE,
    **changes: Any,
) -> ModelResponse:
    output = {
        "status": status,
        "summary": summary,
        "structured_result": {"findings": findings or [], "recommendations": []},
        "proposed_actions": [],
        "confidence": 0.7,
        "limitations": [],
        **changes,
    }
    return ModelResponse(ModelTurn([{"type": "message"}]), usage, text=json.dumps(output))


def action(kind: str = "save_file", **changes: Any) -> dict[str, Any]:
    fields = {
        "save_file": {"destination": "plano.md", "content": "# Plano\n\nAbrir o blog."},
        "send_message": {"content": "O plano está pronto."},
        "send_email": {
            "destination": "ana@example.test",
            "subject": "Plano",
            "content": "Olá, Ana.",
        },
    }.get(kind, {})
    return {
        "type": kind,
        "description": f"Ação {kind}",
        "reason": "A pessoa pediu.",
        "risk": "low",
        "destination": "",
        "subject": "",
        "content": "",
        **fields,
        **changes,
    }


def fact(statement: str, *sources: str) -> dict[str, Any]:
    return {"statement": statement, "kind": "fact", "sources": list(sources)}
