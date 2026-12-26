import json
import subprocess
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from backend.agents.contracts import BRIEF
from backend.agents.tools import TOOLS
from backend.ai.claude_code_provider import ClaudeCodeProvider, find_claude_code
from backend.ai.ports import ModelError, ModelRequest, ToolResult, UserMessage
from backend.core.config import Settings


class FakeProgram:
    def __init__(self, **result: Any) -> None:
        self.result: Any = {
            "subtype": "success",
            "is_error": False,
            "stop_reason": "tool_use",
            "total_cost_usd": 0.0123,
            "usage": {
                "input_tokens": 2,
                "cache_read_input_tokens": 30,
                "cache_creation_input_tokens": 8,
                "output_tokens": 20,
            },
            **result,
        }
        self.calls: list[tuple[list[str], dict[str, Any]]] = []

    def __call__(self, args: list[str], **options: Any) -> "subprocess.CompletedProcess[str]":
        self.calls.append((args, options))
        if isinstance(self.result, Exception):
            raise self.result
        return subprocess.CompletedProcess(args, 0, json.dumps(self.result), "")


def _request(*messages: Any, allow_tools: bool = True) -> ModelRequest:
    return ModelRequest(
        model="claude-opus-5-6",
        instructions="Instruções",
        messages=messages or [UserMessage("Olá")],
        tools=[TOOLS["calculator"].spec("calculator")],
        allow_tools=allow_tools,
        output_schema=BRIEF.schema,
        effort="low",
        max_output_tokens=2000,
        timeout_seconds=5,
        max_cost_usd=Decimal("0.25"),
    )


def _option(args: list[str], name: str) -> str:
    return args[args.index(name) + 1]


def test_runs_isolated_and_never_with_a_paid_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-a-real-key")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "token-de-teste")
    call = {"name": "calculator", "arguments": {"expression": "1+1"}}
    program = FakeProgram(structured_output={"tool_calls": [call], "answer": None})
    response = ClaudeCodeProvider("claude", runner=program).generate(_request())

    args, options = program.calls[0]
    assert _option(args, "--tools") == ""
    assert _option(args, "--max-budget-usd") == "0.25"
    assert {"--restricted", "--strict-mcp-config", "--no-session-persistence"} <= set(args)
    assert not {"ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"} & set(options["env"])
    assert options["env"]["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == "2000"
    assert options["env"]["DISABLE_PROMPT_CACHING"] == "1"
    assert Path(options["cwd"]) != Path.cwd()
    assert response.tool_calls[0].name == "calculator"
    assert (response.usage.input_tokens, response.usage.reported_cost) == (40, Decimal("0.0123"))


def test_conversation_keeps_order_and_marks_results_as_data() -> None:
    call = {"name": "calculator", "arguments": {"expression": "1+1"}}
    program = FakeProgram(structured_output={"tool_calls": [call], "answer": None})
    provider = ClaudeCodeProvider("claude", runner=program)
    first = provider.generate(_request())
    call_id = first.tool_calls[0].call_id
    program.result["structured_output"] = {"answer": {"summary": "Dois."}}
    last = provider.generate(
        _request(
            UserMessage("Olá"), first.turn, ToolResult(call_id, '{"ref":"R1"}'), allow_tools=False
        )
    )
    assert json.loads(last.text) == {"summary": "Dois."}
    args, options = program.calls[1]
    items = json.loads(options["input"])
    assert [item["tipo"] for item in items] == ["pedido", "sua_resposta", "resultado"]
    assert items[1]["id"] == items[2]["id"] == call_id and items[2]["conteudo"] == {"ref": "R1"}
    assert list(json.loads(_option(args, "--json-schema"))["properties"]) == ["answer"]


@pytest.mark.parametrize(
    ("result", "field"),
    [
        ({"stop_reason": "refusal"}, "refusal"),
        ({"is_error": True, "result": "exceeded the 2000 output token maximum"}, "truncated"),
        ({"subtype": "error_max_budget_usd"}, "truncated"),
        ({"subtype": "error_max_structured_output_retries"}, "malformed"),
        ({"structured_output": {"tool_calls": [], "answer": None}}, "malformed"),
        ({"structured_output": None}, "malformed"),
    ],
)
def test_unusable_answers_are_flagged(result: dict[str, Any], field: str) -> None:
    response = ClaudeCodeProvider("claude", runner=FakeProgram(**result)).generate(_request())
    assert getattr(response, field) not in (None, False) and response.tool_calls == []


@pytest.mark.parametrize(
    ("status", "text", "code", "retryable"),
    [
        (401, "expired", "provider_auth", False),
        (None, "Not logged in · Please run /login", "provider_auth", False),
        (429, "You've hit your limit · resets 3pm", "provider_quota", False),
        (529, "overloaded", "provider_error", True),
        (404, "xyz", "model_unavailable", False),
        (None, "boom", "provider_rejected", False),
    ],
)
def test_errors_have_safe_messages(status: Any, text: str, code: str, retryable: bool) -> None:
    program = FakeProgram(is_error=True, api_error_status=status, result=text)
    with pytest.raises(ModelError) as caught:
        ClaudeCodeProvider("claude", runner=program).generate(_request())
    assert (caught.value.code, caught.value.retryable) == (code, retryable)
    assert text not in caught.value.message


def test_timeout_and_missing_program() -> None:
    program = FakeProgram()
    program.result = subprocess.TimeoutExpired("claude", 5)
    with pytest.raises(ModelError, match="prazo"):
        ClaudeCodeProvider("claude", runner=program).generate(_request())


def test_newest_installed_version_is_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda _: None)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    assert find_claude_code() is None
    for version in ("2.1.99/a", "2.1.358/b"):
        folder = tmp_path / "local/Claude-Data/x/claude-code" / version
        folder.mkdir(parents=True)
        (folder / "claude.exe").touch()
    assert "2.1.358" in (find_claude_code() or "")


def test_personal_login_is_refused_in_production(settings: Settings) -> None:
    values: dict[str, Any] = settings.model_dump() | {
        "app_env": "production",
        "frontend_url": "https://nexus.example",
        "ai_provider": "claude_code",
    }
    with pytest.raises(ValidationError, match="claude_code"):
        Settings.model_validate(values)
