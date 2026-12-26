"""Regras do deploy que não podem se perder em uma edição. Os contêineres rodam só no CI."""

from pathlib import Path
from typing import Any

import pytest
import yaml

from backend.core.config import Settings
from scripts.production_env import main as production_env

DEPLOY = Path(__file__).parents[2] / "deploy"


@pytest.fixture(scope="module")
def compose() -> dict[str, Any]:
    loaded: dict[str, Any] = yaml.safe_load(
        (DEPLOY / "docker-compose.yml").read_text(encoding="utf-8")
    )
    return loaded


def test_only_the_proxy_is_reachable_from_outside(compose: dict[str, Any]) -> None:
    services = compose["services"]
    assert [name for name, item in services.items() if "ports" in item] == ["caddy"]
    assert compose["networks"]["data"]["internal"] is True
    for name in ("postgres", "redis", "prepare", "backup"):
        assert services[name]["networks"] == ["data"]


def test_the_app_never_receives_the_table_owner_password(compose: dict[str, Any]) -> None:
    holders = {
        name
        for name, item in compose["services"].items()
        if "POSTGRES_PASSWORD" in str(item.get("environment", {}))
    }
    assert holders == {"postgres", "prepare", "backup"}


def test_forwarded_addresses_are_trusted_only_from_the_proxy(compose: dict[str, Any]) -> None:
    services = compose["services"]
    address = services["caddy"]["networks"]["edge"]["ipv4_address"]
    assert services["api"]["environment"]["FORWARDED_ALLOW_IPS"] == address


def test_images_are_pinned_and_do_not_run_as_root() -> None:
    for path in DEPLOY.glob("*.Dockerfile"):
        lines = path.read_text(encoding="utf-8").splitlines()
        assert all("@sha256:" in line for line in lines if line.startswith("FROM")), path.name
        assert any(line.startswith("USER ") for line in lines), path.name


def test_production_env_creates_valid_and_unique_secrets(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert production_env(["nexus.exemplo.com"], tmp_path) == 0
    files = {name: (tmp_path / name).read_text(encoding="utf-8") for name in (".env", "app.env")}
    values = dict(
        line.split("=", 1)
        for content in files.values()
        for line in content.splitlines()
        if "=" in line and not line.startswith("#")
    )
    names = ("POSTGRES_PASSWORD", "APP_DB_PASSWORD", "REDIS_PASSWORD", "APP_SECRET_KEY")
    chosen = [values[name] for name in names]
    assert len(set(chosen)) == 4
    printed = capsys.readouterr().out
    assert not any(secret in printed for secret in chosen)
    settings = Settings(
        _env_file=None,
        app_env="production",
        app_secret_key=values["APP_SECRET_KEY"],
        frontend_url=f"https://{values['NEXUS_DOMAIN']}",
        database_url=f"postgresql+psycopg://nexus_app:{values['APP_DB_PASSWORD']}@postgres/nexus",
        redis_url=f"redis://:{values['REDIS_PASSWORD']}@redis/0",
        ai_provider=values["AI_PROVIDER"],
    )
    assert settings.mfa_mandatory

    # Rodar de novo trocaria as senhas de um banco em uso.
    assert production_env(["nexus.exemplo.com"], tmp_path) == 1
    assert (tmp_path / ".env").read_text(encoding="utf-8") == files[".env"]


def test_production_env_accepts_only_a_domain(tmp_path: Path) -> None:
    for wrong in ("https://nexus.exemplo.com", "nexus exemplo", "a\nDEMO_MODE=true"):
        assert production_env([wrong], tmp_path) == 1
    assert list(tmp_path.iterdir()) == []


def test_the_image_keeps_the_files_the_skills_registry_reads() -> None:
    ignored = (DEPLOY.parent / ".dockerignore").read_text(encoding="utf-8").splitlines()
    # A última regra que casa vence.
    assert ignored.index("!backend/skills/*/tests") > ignored.index("**/tests")
    assert {"**/.env", "**/.env.*", "deploy/*.env"} <= set(ignored)
