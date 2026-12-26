import json
from decimal import Decimal
from typing import Any

import httpx2
import pytest
from pydantic import ValidationError

from backend.agents.calculator import calculate
from backend.agents.contracts import BRIEF
from backend.agents.definition import AgentDefinition, load_registry
from backend.agents.tools import TOOLS, _shorten
from backend.ai.anthropic_provider import AnthropicProvider
from backend.ai.ports import (
    ModelError,
    ModelRequest,
    ModelResponse,
    TokenUsage,
    ToolResult,
    UserMessage,
)
from backend.ai.pricing import PRICES
from backend.missions.contracts import PLAN_REVIEW, plan_contract, review_contract
from backend.organization.catalog import load_catalog
from backend.skills.registry import load_skills


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("0.1 + 0.2", "0.3"),
        ("(1200 - 300) / 4", "225"),
        ("-3 ** 2", "-9"),
        ("17 % 5", "2"),
        ("1000 * 1.05 ** 2", "1102.5000"),
    ],
)
def test_calculator_is_exact(expression: str, expected: str) -> None:
    assert calculate(expression) == Decimal(expected)


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os')",
        "a + 1",
        "1 / 0",
        "2 ** 99999",
        "9 ** 999 ** 9",
        "True + 1",
        "",
        "(" * 250,
    ],
)
def test_calculator_refuses_everything_else(expression: str) -> None:
    with pytest.raises(ValueError):
        calculate(expression)


def test_every_job_in_the_catalog_has_a_definition() -> None:
    registry = load_registry()
    agents = load_catalog().agents
    assert len(registry) == 47 and set(registry) == {agent.code for agent in agents}
    assert "ai_costs" not in registry["EXEC-001"].tools
    # Só quem tem subordinados delega.
    leads = {agent.reports_to for agent in agents if agent.reports_to}
    assert {code for code, item in registry.items() if item.delegation} == leads
    # O dono de cada skill precisa poder usá-la, e nenhuma ferramenta fica sem uso.
    skills = load_skills()
    assert [c for c, s in skills.items() if c not in registry[s.metadata.owner].skills] == []
    assert {tool for item in registry.values() for tool in item.tools} == set(TOOLS)
    text = registry["EXEC-001"].instructions(name="CEO", mission="M", department="Executivo")
    assert "depois de aprovada por uma pessoa" in text and "Nunca invente" in text


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"tools": ["send_money"]}, "não existe"),
        ({"permissions": []}, "exige a permissão"),
        ({"skills": ["send_money"]}, "a skill send_money não existe"),
        ({"delegation": None}, "delegar exige"),
        ({"autonomous": True}, "Extra inputs"),
    ],
)
def test_unsafe_definitions_are_rejected(change: dict[str, Any], message: str) -> None:
    data = load_registry()["EXEC-003"].model_dump()
    with pytest.raises(ValidationError, match=message):
        AgentDefinition.model_validate({**data, **change})


def _objects(schema: Any) -> list[dict[str, Any]]:
    if isinstance(schema, list):
        return [found for item in schema for found in _objects(item)]
    if not isinstance(schema, dict):
        return []
    own = [schema] if schema.get("type") == "object" else []
    return own + [found for item in schema.values() for found in _objects(item)]


@pytest.mark.parametrize(
    "schema",
    [
        BRIEF.schema,
        plan_contract([]).schema,
        PLAN_REVIEW.schema,
        review_contract(1).schema,
        *(tool.arguments.model_json_schema() for tool in TOOLS.values()),
        *(skill.input_schema for skill in load_skills().values()),
    ],
)
def test_schemas_follow_the_strict_subset(schema: dict[str, Any]) -> None:
    objects = _objects(schema)
    assert objects
    for item in objects:
        assert item["additionalProperties"] is False
        assert set(item.get("required", [])) == set(item["properties"])
    text = json.dumps(schema)
    for keyword in ("minLength", "maxLength", "minimum", "maximum", "pattern", "allOf", "default"):
        assert f'"{keyword}"' not in text


def test_cost_separates_cached_tokens_and_long_context() -> None:
    price = PRICES["claude-sonnet-5-6"]
    usage = TokenUsage(input_tokens=10_000, cached_tokens=6000, output_tokens=1000)
    assert price.cost(usage) == Decimal("0.018600")
    assert price.affordable_output(Decimal("0.05"), 4000) == 4000
    assert price.affordable_output(Decimal("0.001"), 4000) == 0
    haiku = PRICES["claude-haiku-5-5"]
    assert haiku.cost(TokenUsage(input_tokens=100_000)) == Decimal("0.010000")
    assert haiku.cost(TokenUsage(input_tokens=100_001)) == Decimal("0.050001")


def _provider(handler: Any) -> AnthropicProvider:
    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    return AnthropicProvider("sk-test-not-a-real-key", http_client=client)


def _request(*messages: Any, allow_tools: bool = True) -> ModelRequest:
    return ModelRequest(
        model="claude-haiku-5-5",
        instructions="Instruções",
        messages=messages or [UserMessage("Olá")],
        tools=[TOOLS["calculator"].spec("calculator")],
        allow_tools=allow_tools,
        output_schema=BRIEF.schema,
        effort="low",
        max_output_tokens=2000,
        timeout_seconds=5,
    )


def _body(content: list[dict[str, Any]], stop: str = "end_turn", **extra: Any) -> dict[str, Any]:
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": content,
        "stop_reason": stop,
        "stop_sequence": None,
        "usage": {
            "input_tokens": 50,
            "cache_read_input_tokens": 40,
            "cache_creation_input_tokens": 10,
            "output_tokens": 20,
            "output_tokens_details": {"thinking_tokens": 5},
        },
        **extra,
    }


def _tool_use(index: int) -> dict[str, Any]:
    return {
        "type": "tool_use",
        "id": f"toolu_{index}",
        "name": "calculator",
        "input": {"expression": "1+1"},
    }


def test_claude_round_trip_returns_thinking_untouched() -> None:
    sent: list[dict[str, Any]] = []
    content = [
        {"type": "thinking", "thinking": "", "signature": "opaco"},
        _tool_use(1),
        _tool_use(2),
    ]

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return httpx2.Response(200, json=_body(content, "tool_use"))

    provider = _provider(handler)
    first = provider.generate(_request())
    assert json.loads(first.tool_calls[0].arguments) == {"expression": "1+1"}
    assert first.usage == TokenUsage(100, 20, 40, 10, 5)
    results = [ToolResult("toolu_1", "2"), ToolResult("toolu_2", "2")]
    provider.generate(_request(UserMessage("Olá"), first.turn, *results, allow_tools=False))

    assert sent[0]["tools"][0]["strict"] is True
    assert sent[0]["output_config"]["format"]["type"] == "json_schema"
    assert sent[0]["tool_choice"] == {"type": "auto"}
    assert sent[1]["tool_choice"] == {"type": "none"}
    assert [message["role"] for message in sent[1]["messages"]] == ["user", "assistant", "user"]
    assert sent[1]["messages"][1]["content"] == content
    answers = sent[1]["messages"][2]["content"]
    assert [item["tool_use_id"] for item in answers] == ["toolu_1", "toolu_2"]


def test_claude_stop_reasons_are_reported_and_stop_tools() -> None:
    def respond(stop: str) -> ModelResponse:
        body = _body([_tool_use(1)], stop)
        return _provider(lambda _: httpx2.Response(200, json=body)).generate(_request())

    refused = respond("refusal")
    assert refused.refusal is not None and refused.tool_calls == []
    truncated = respond("max_tokens")
    assert truncated.truncated and truncated.tool_calls == []
    malformed = respond("schema_enforcement_failed")
    assert malformed.malformed and malformed.tool_calls == []


@pytest.mark.parametrize(
    ("status", "message", "expected", "retryable"),
    [
        (401, "invalid x-api-key", "provider_auth", False),
        (404, "model not found", "model_unavailable", False),
        (400, "Your credit balance is too low to access the API", "provider_quota", False),
        (402, "billing", "provider_quota", False),
        (429, "rate limit", "provider_rate_limit", True),
        (500, "internal", "provider_error", True),
        (529, "overloaded", "provider_error", True),
        (400, "bad", "provider_rejected", False),
    ],
)
def test_claude_errors_never_leak_details(
    status: int, message: str, expected: str, retryable: bool
) -> None:
    error = {"type": "error", "error": {"type": "x", "message": f"{message} sk-ant-abcdefgh1234"}}
    provider = _provider(lambda _: httpx2.Response(status, json=error))
    with pytest.raises(ModelError) as caught:
        provider.generate(_request())
    assert (caught.value.code, caught.value.retryable) == (expected, retryable)
    assert "sk-" not in caught.value.message


def test_long_summaries_are_cut_between_words_and_marked() -> None:
    assert _shorten("curto", 10) == "curto"
    assert _shorten("plataforma e domínio", 16) == "plataforma e [cortado]"
