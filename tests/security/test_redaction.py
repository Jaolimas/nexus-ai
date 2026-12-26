import json
import logging

import pytest

from backend.core.logging import JsonFormatter, redact


@pytest.mark.parametrize(
    "text",
    [
        "postgresql+psycopg://nexus:S3GREDO@db:5432/nexus",
        "redis://:S3GREDO@cache/0",
        "Authorization: Bearer S3GREDO.abc",
        "https://api.example/v1?api_key=S3GREDO&q=1",
        "ANTHROPIC_API_KEY=S3GREDO",
        "x-api-key: S3GREDO",
        "sk-S3GREDO12345678",
        "sk-ant-api03-S3GREDO12345678",
    ],
)
def test_secrets_inside_text_are_removed(text: str) -> None:
    assert "S3GREDO" not in redact(text)


def test_sensitive_keys_are_removed_at_any_depth() -> None:
    result = redact(
        {"a": [{"password": "x", "ok": 1}], "Api-Key": "y", "session_token": "z", "input_tokens": 7}
    )
    assert result == {
        "a": [{"password": "[REDACTED]", "ok": 1}],
        "Api-Key": "[REDACTED]",
        "session_token": "[REDACTED]",
        "input_tokens": 7,
    }


def test_formatter_redacts_messages_extras_and_exceptions() -> None:
    try:
        raise RuntimeError("falhou em redis://:S3GREDO@cache/0")
    except RuntimeError as error:
        record = logging.LogRecord(
            "t", 40, "f", 1, "token=S3GREDO", None, (type(error), error, error.__traceback__)
        )
    record.password = "S3GREDO"
    line = JsonFormatter().format(record)
    assert "S3GREDO" not in line
    assert json.loads(line)["level"] == "error"
