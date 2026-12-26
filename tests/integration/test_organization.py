from collections.abc import Callable

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text, update
from sqlalchemy.orm import Session

from backend.audit.models import AuditLog
from backend.identity.models import Organization, Role, User
from backend.identity.rbac import VIEWER
from backend.organization.catalog import sync_all_organizations, sync_catalog
from backend.organization.models import Agent
from tests.conftest import Account, alembic_config

Login = Callable[[Account], None]


@pytest.fixture
def signed_in(client: TestClient, owner: Account, login: Login) -> TestClient:
    login(owner)
    return client


def test_new_corporation_has_every_position_but_nobody_active(signed_in: TestClient) -> None:
    page = signed_in.get("/api/v1/agents").json()
    assert page["total"] == len(page["items"]) == 47
    assert {agent["status"] for agent in page["items"]} == {"planned"}
    assert page["items"][0]["code"] == "EXEC-001"


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"department": "leg"}, ["LEG-001", "LEG-002", "LEG-003"]),
        ({"q": "fact check"}, ["AUD-002"]),
        ({"q": "tech-00", "limit": "2", "offset": "1"}, ["TECH-002", "TECH-003"]),
        ({"q": "contas a pagar"}, ["FIN-002"]),
        ({"q": "%"}, []),
        ({"status": "active"}, []),
    ],
)
def test_agents_can_be_filtered(
    signed_in: TestClient, params: dict[str, str], expected: list[str]
) -> None:
    page = signed_in.get("/api/v1/agents", params=params).json()
    assert [agent["code"] for agent in page["items"]] == expected


def test_agent_profile_shows_both_directions_of_the_hierarchy(signed_in: TestClient) -> None:
    agent = signed_in.get("/api/v1/agents/exec-002").json()
    assert agent["manager"]["code"] == "EXEC-001"
    assert [report["code"] for report in agent["reports"]] == ["EXEC-004", "OPS-001"]
    assert signed_in.get("/api/v1/agents/EXEC-999").status_code == 404


def test_finance_is_led_from_the_executive_office(signed_in: TestClient) -> None:
    departments = signed_in.get("/api/v1/departments").json()
    assert len(departments) == 10
    finance = signed_in.get("/api/v1/departments/FIN").json()
    assert finance["lead"]["code"] == "EXEC-003"
    assert len(finance["agents"]) == 5
    assert finance in departments
    assert signed_in.get("/api/v1/departments/XXX").status_code == 404


def test_dashboard_reports_real_state(signed_in: TestClient, db: Session) -> None:
    db.execute(update(Agent).where(Agent.employee_code == "EXEC-001").values(status="active"))
    db.commit()
    body = signed_in.get("/api/v1/dashboard").json()
    statuses = [agent["status"] for item in body["departments"] for agent in item["agents"]]
    assert statuses.count("active") == 1 and len(statuses) == 47
    assert [entry["event_type"] for entry in body["recent_activity"]] == [
        "auth.login",
        "organization.created",
    ]
    assert len(body["components"]) == 4


def test_dashboard_hides_what_the_role_cannot_see(
    client: TestClient, owner: Account, login: Login, db: Session
) -> None:
    user = db.scalars(select(User)).one()
    user.roles = [db.scalars(select(Role).where(Role.code == VIEWER)).one()]
    db.commit()
    login(owner)
    body = client.get("/api/v1/dashboard").json()
    assert body["recent_activity"] is None
    assert len(body["departments"]) == 10


@pytest.mark.parametrize("path", ["dashboard", "agents", "agents/EXEC-001", "departments"])
def test_organization_requires_a_session(client: TestClient, path: str) -> None:
    assert client.get(f"/api/v1/{path}").status_code == 401


def test_other_organizations_are_invisible(signed_in: TestClient, db: Session) -> None:
    other = Organization(name="Outra")
    db.add(other)
    db.flush()
    sync_catalog(db, other.id)
    db.execute(update(Agent).where(Agent.organization_id == other.id).values(name="INTRUSO"))
    db.commit()
    assert signed_in.get("/api/v1/agents").json()["total"] == 47
    for path in ("agents", "agents/EXEC-001", "departments", "dashboard"):
        assert "INTRUSO" not in signed_in.get(f"/api/v1/{path}").text


def test_sync_restores_the_catalog_without_touching_status(owner: Account, db: Session) -> None:
    assert sync_all_organizations(db) == 0
    db.execute(
        update(Agent)
        .where(Agent.employee_code == "MAR-004")
        .values(name="Antigo", status="active", manager_id=None)
    )
    db.commit()
    db.expire_all()
    assert sync_all_organizations(db) > 0
    agent = db.scalars(select(Agent).where(Agent.employee_code == "MAR-004")).one()
    assert (agent.name, agent.status) == ("Copywriter", "active")
    assert agent.manager is not None and agent.manager.employee_code == "MAR-001"
    events = db.scalars(select(AuditLog.event_type)).all()
    assert events.count("organization.catalog_synced") == 1


def test_upgrade_from_sprint_1_keeps_existing_owners_working(empty_database: str) -> None:
    engine = create_engine(empty_database)
    with alembic_config(empty_database) as config:
        command.upgrade(config, "0001")
        with engine.begin() as connection:
            connection.execute(text("INSERT INTO organizations (name) VALUES ('Antiga')"))
            connection.execute(
                text(
                    "INSERT INTO roles (organization_id, code, name) "
                    "SELECT id, 'owner', 'Proprietário' FROM organizations"
                )
            )
        command.upgrade(config, "head")
    with Session(engine) as db:
        assert sync_all_organizations(db) > 0
        assert len(db.scalars(select(Agent)).all()) == 47
        role = db.scalars(select(Role)).one()
        assert {permission.code for permission in role.permissions} == {
            "organization.read",
            "agents.run",
            "agents.manage",
            "usage.read",
            "data.read",
            "integrations.manage",
            "approvals.read",
            "approvals.decide",
            "approvals.manage",
            "knowledge.read",
            "knowledge.manage",
        }
    engine.dispose()
