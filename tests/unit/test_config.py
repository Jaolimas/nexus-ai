import secrets
from typing import Any

import pytest
from pydantic import ValidationError

from backend.core.config import Settings


def make(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "app_secret_key": secrets.token_urlsafe(48),
        "database_url": "postgresql+psycopg://u:p@db/nexus",
        "redis_url": "redis://cache/0",
        "redis_emulated": False,
        "app_env": "production",
        "frontend_url": "https://nexus.example",
    }
    return Settings(_env_file=None, **(values | overrides))


def test_production_uses_host_prefixed_cookie() -> None:
    assert make().session_cookie_name == "__Host-nexus_session"


@pytest.mark.parametrize(
    "overrides",
    [
        {"app_secret_key": "replace_me"},
        {"app_secret_key": "curta"},
        {"frontend_url": "http://nexus.example"},
        {"redis_emulated": True},
        {"database_url": "postgresql+psycopg://nexus:replace_me@db/nexus"},
    ],
)
def test_production_refuses_unsafe_configuration(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        make(**overrides)


def test_secrets_do_not_appear_when_settings_are_printed() -> None:
    settings = make(database_url="postgresql+psycopg://u:hunter2-db@db/nexus")
    assert "hunter2-db" not in repr(settings)
    assert settings.app_secret_key.get_secret_value() not in repr(settings)
