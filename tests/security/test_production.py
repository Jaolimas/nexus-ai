"""O que só vale em produção ou na demonstração: conta limitada do banco, trava e limpeza."""

import secrets
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from apps.api.app import create_app
from backend.audit.models import SecurityEvent
from backend.core.config import Settings
from backend.core.database import build_engine
from backend.core.errors import AppError
from backend.identity.models import Organization, UserSession
from backend.identity.service import IdentityService
from backend.integrations.models import DataRecord, IntegrationCall
from backend.system.database_role import grant_app_role
from backend.system.retention import clean
from backend.system.startup import UnsafeStartup, verify_database
from tests.conftest import ORIGIN, Account
from tests.integration.test_agent_runs import activate
from tests.integration.test_missions import Team, approved


@pytest.fixture
def limited(settings: Settings) -> Iterator[Settings]:
    """A mesma instalação, com a aplicação usando a conta limitada."""
    owner_url = settings.database_url.get_secret_value()
    role = f"app_{uuid4().hex[:12]}"
    url = make_url(owner_url).set(username=role, password=secrets.token_urlsafe(16))
    yield settings.model_copy(
        update={
            "database_url": SecretStr(url.render_as_string(hide_password=False)),
            "migration_database_url": SecretStr(owner_url),
        }
    )
    admin = make_url(owner_url).set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(admin, autocommit=True) as connection:
        if connection.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone():
            connection.execute(f"DROP OWNED BY {role}")
            connection.execute(f"DROP ROLE {role}")


def test_limited_account_runs_a_whole_mission(limited: Settings, owner: Account) -> None:
    grant_app_role(limited)
    # Rodar de novo, como a cada deploy, não falha.
    grant_app_role(limited)
    app = create_app(limited, Team())
    with TestClient(app, headers={"Origin": ORIGIN}) as client:
        credentials = {"email": owner.email, "password": owner.password}
        assert client.post("/api/v1/auth/login", json=credentials).status_code == 200
        activate(client, "EXEC-001", "EXEC-002", "EXEC-003", "EXEC-004")
        assert approved(client)["status"] == "completed"
        assert client.get("/health/ready").status_code == 200


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM audit_logs",
        "UPDATE audit_logs SET event_type = 'x'",
        "TRUNCATE audit_logs",
        "ALTER TABLE audit_logs DISABLE TRIGGER ALL",
        "DROP TABLE audit_logs",
        "CREATE TABLE public.outra (id int)",
        "CREATE TABLE langgraph.outra (id int)",
        "UPDATE alembic_version SET version_num = 'x'",
        "SET session_replication_role = replica",
    ],
)
def test_limited_account_cannot_touch_structure_or_audit(
    limited: Settings, owner: Account, statement: str
) -> None:
    grant_app_role(limited)
    engine = build_engine(limited)
    with pytest.raises(DBAPIError, match=r"permission denied|must be owner"), engine.begin() as db:
        db.execute(text(statement))
    engine.dispose()


def test_grant_refuses_the_owner_account(settings: Settings) -> None:
    with pytest.raises(AppError, match="contas diferentes"):
        grant_app_role(settings)


def test_production_refuses_an_account_that_owns_the_tables(
    settings: Settings, limited: Settings, owner: Account
) -> None:
    production = {"app_env": "production"}
    engine = create_engine(settings.database_url.get_secret_value())
    with pytest.raises(UnsafeStartup, match="dona das tabelas"):
        verify_database(engine, settings.model_copy(update=production))
    engine.dispose()
    grant_app_role(limited)
    engine = build_engine(limited)
    verify_database(engine, limited.model_copy(update=production))
    engine.dispose()


def test_demo_and_real_data_never_share_an_installation(
    settings: Settings, owner: Account, db: Session
) -> None:
    engine = build_engine(settings)
    with pytest.raises(UnsafeStartup, match="organização real"):
        verify_database(engine, settings.model_copy(update={"demo_mode": True}))
    db.execute(text("UPDATE organizations SET is_demo = true"))
    db.commit()
    with pytest.raises(UnsafeStartup, match="demonstração"):
        verify_database(engine, settings)
    engine.dispose()


@pytest.fixture
def demo(settings: Settings, db: Session) -> Iterator[TestClient]:
    IdentityService(db, settings).create_owner(
        organization_name="Demonstração",
        email="demo@example.test",
        display_name="Visita",
        password=secrets.token_urlsafe(24),
        demo=True,
    )
    app = create_app(settings.model_copy(update={"demo_mode": True}))
    with TestClient(app, headers={"Origin": ORIGIN}) as client:
        yield client


def test_demo_opens_without_a_password_and_changes_nothing(demo: TestClient, db: Session) -> None:
    user = demo.post("/api/v1/auth/demo").json()
    assert user["demo"] is True
    assert user["mfa_setup_required"] is False
    assert demo.get("/api/v1/dashboard").status_code == 200
    before = db.scalar(text("SELECT count(*) FROM audit_logs"))
    for method, path, body in (
        ("PUT", "/api/v1/agents/EXEC-001/status", {"status": "active"}),
        ("POST", "/api/v1/missions", {"objective": "Um objetivo qualquer."}),
        ("POST", "/api/v1/auth/mfa/setup", {"password": "x"}),
        ("DELETE", f"/api/v1/documents/{uuid4()}", None),
    ):
        refused = demo.request(method, path, json=body)
        assert refused.status_code == 403
        assert refused.json()["error"]["code"] == "demo_read_only"
    db.rollback()
    assert db.scalar(text("SELECT count(*) FROM audit_logs")) == before


def test_demo_door_does_not_exist_in_a_real_installation(
    client: TestClient, owner: Account
) -> None:
    assert client.post("/api/v1/auth/demo").status_code == 404
    assert not client.cookies


def test_retention_keeps_evidence_and_recent_data(
    settings: Settings, owner: Account, db: Session
) -> None:
    organization = db.scalars(select(Organization.id)).one()
    now = datetime.now(UTC)

    def record(days: int) -> DataRecord:
        row = DataRecord(
            connector="ibge",
            connector_version=1,
            query_key=uuid4().hex,
            query={},
            source_url="https://example.test",
            fetched_at=now - timedelta(days=days),
            raw={},
            data={},
            warnings=[],
        )
        db.add(row)
        db.flush()
        return row

    old, cited, recent = record(400), record(400), record(1)
    db.add(
        IntegrationCall(
            organization_id=organization, connector="ibge", status="ok", record_id=cited.id
        )
    )
    db.add(
        IntegrationCall(
            organization_id=organization,
            connector="ibge",
            status="ok",
            created_at=now - timedelta(days=400),
        )
    )
    for days in (1, 200):
        db.add(
            SecurityEvent(
                event_type="auth.login_failed",
                severity="warning",
                created_at=now - timedelta(days=days),
            )
        )
    db.commit()
    kept_audit = db.scalar(text("SELECT count(*) FROM audit_logs"))
    removed = clean(db, settings)
    assert removed["data_records"] == removed["integration_calls"] == 1
    assert removed["security_events"] == 1
    assert set(db.scalars(select(DataRecord.id))) == {cited.id, recent.id}
    assert old.id != cited.id
    assert db.scalar(select(func.count()).select_from(UserSession)) == 0
    assert db.scalar(text("SELECT count(*) FROM audit_logs")) == kept_audit
