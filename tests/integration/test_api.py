import re
from collections.abc import Callable
from pathlib import Path
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from apps.api.app import create_app
from backend.audit.service import record_audit
from backend.core.config import Settings
from backend.identity.models import Organization
from tests.conftest import Account

Login = Callable[[Account], None]


def test_ready_checks_real_dependencies(client: TestClient) -> None:
    assert client.get("/health/live").json() == {"status": "ok"}
    response = client.get("/health/ready")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})


def test_outage_is_visible_and_does_not_leak_details(settings: Settings) -> None:
    down = settings.model_copy(
        update={"database_url": SecretStr("postgresql+psycopg://u:S3GREDO@127.0.0.1:1/x")}
    )
    with TestClient(create_app(down)) as client:
        assert client.get("/health/live").status_code == 200
        ready = client.get("/health/ready")
        assert (ready.status_code, ready.json()) == (503, {"status": "unavailable"})
        login = client.post("/api/v1/auth/login", json={"email": "a@b.test", "password": "x"})
        assert login.status_code == 503
        assert "S3GREDO" not in login.text


def test_status_reports_each_component(client: TestClient, owner: Account, login: Login) -> None:
    login(owner)
    body = client.get("/api/v1/system/status").json()
    components = {item["id"]: item for item in body["components"]}
    assert set(components) == {"postgres", "pgvector", "migrations", "redis"}
    assert {item["status"] for item in components.values()} == {"ok"}
    assert components["postgres"]["latency_ms"] > 0


def test_unmigrated_database_is_not_ready(
    settings: Settings, client: TestClient, db: Session
) -> None:
    from sqlalchemy import text

    db.execute(text("UPDATE alembic_version SET version_num = 'antiga'"))
    db.commit()
    assert client.get("/health/ready").status_code == 503


def test_audit_links_the_request_and_paginates(
    client: TestClient, owner: Account, db: Session
) -> None:
    response = client.post(
        "/api/v1/auth/login", json={"email": owner.email, "password": owner.password}
    )
    correlation = response.headers["x-correlation-id"]
    UUID(correlation)

    seen: list[str] = []
    cursor: str | None = None
    while True:
        params = {"limit": "1"} | ({"cursor": cursor} if cursor else {})
        page = client.get("/api/v1/audit-logs", params=params).json()
        seen += [item["event_type"] for item in page["items"]]
        if len(seen) == 1:
            assert page["items"][0]["correlation_id"] == correlation
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert seen == ["auth.login", "organization.created"]
    assert client.get("/api/v1/audit-logs", params={"cursor": "lixo"}).status_code == 422


def test_audit_never_shows_another_organization(
    client: TestClient, owner: Account, login: Login, db: Session
) -> None:
    other = Organization(name="Outra")
    db.add(other)
    db.flush()
    record_audit(
        db,
        organization_id=other.id,
        actor_type="agent",
        actor_id=uuid4(),
        event_type="confidencial",
        details={"api_key": "S3GREDO"},
    )
    db.commit()
    login(owner)
    body = client.get("/api/v1/audit-logs")
    assert "confidencial" not in body.text


def test_unexpected_error_is_standard_and_traceable(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/explode")
    def explode() -> None:
        raise RuntimeError("detalhe interno")

    with TestClient(app) as client:
        response = client.get("/explode")
    assert response.status_code == 500
    assert "detalhe interno" not in response.text
    assert response.json()["error"]["correlation_id"] == response.headers["x-correlation-id"]
    assert response.headers["x-content-type-options"] == "nosniff"


def test_unknown_address_uses_the_standard_error(client: TestClient) -> None:
    response = client.get("/api/v1/nada")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_the_deploy_asks_for_a_health_address_that_exists(client: TestClient) -> None:
    compose = Path(__file__).parents[2] / "deploy" / "docker-compose.yml"
    found = re.search(r"http://127\.0\.0\.1:8000(/[^']+)", compose.read_text(encoding="utf-8"))
    assert found
    assert client.get(found[1]).status_code == 200
