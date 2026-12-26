"""A API só registra o pedido; quem trabalha é o processo separado."""

import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from apps.api.app import create_app
from backend import worker
from backend.agents.models import AgentRun
from backend.core.config import Settings
from backend.identity.models import User
from backend.missions.models import Mission
from backend.services import Services, build_services
from tests.conftest import ORIGIN, Account
from tests.integration.test_agent_runs import activate, finish, start
from tests.integration.test_missions import Team, approved, create, decide, wait
from tests.scripted_provider import ScriptedProvider, answer


@pytest.fixture
def queued(settings: Settings) -> Settings:
    return settings.model_copy(update={"execution_mode": "worker"})


def connect(settings: Settings, provider: object, owner: Account) -> TestClient:
    client = TestClient(create_app(settings, provider), headers={"Origin": ORIGIN})  # type: ignore[arg-type]
    credentials = {"email": owner.email, "password": owner.password}
    assert client.post("/api/v1/auth/login", json=credentials).status_code == 200
    return client


@pytest.fixture
def provider() -> ScriptedProvider:
    return ScriptedProvider()


@pytest.fixture
def client(queued: Settings, provider: ScriptedProvider, owner: Account) -> Iterator[TestClient]:
    with connect(queued, provider, owner) as test_client:
        yield test_client


@pytest.fixture
def work(queued: Settings, provider: ScriptedProvider) -> Iterator[Services]:
    services = build_services(queued, provider, executes=True)
    yield services
    services.shutdown()


def test_a_task_waits_for_the_worker_and_starts_once(
    client: TestClient, work: Services, provider: ScriptedProvider, db: Session
) -> None:
    activate(client, "EXEC-001")
    provider.replies = [answer()]
    run_id = start(client)
    time.sleep(0.2)
    assert provider.requests == []
    before = db.scalars(select(AgentRun.deadline_at)).one()

    assert worker.poll(work) == 1
    assert worker.poll(work) == 0
    assert finish(client, run_id)["status"] == "completed"
    assert len(provider.requests) == 1
    db.rollback()
    assert db.scalars(select(AgentRun.deadline_at)).one() > before


def test_permission_is_checked_again_when_the_work_starts(
    client: TestClient, work: Services, provider: ScriptedProvider, db: Session
) -> None:
    activate(client, "EXEC-001")
    run_id = start(client)
    db.execute(update(User).values(is_active=False))
    db.commit()
    assert worker.poll(work) == 0
    run = db.get_one(AgentRun, run_id)
    assert (run.status, run.error_code) == ("failed", "not_started")
    assert provider.requests == []


@pytest.fixture
def running(queued: Settings, owner: Account) -> Iterator[tuple[TestClient, Team]]:
    """A API e um worker de verdade, cada um com as suas conexões."""
    team = Team()
    services = build_services(queued, team, executes=True)
    stop = threading.Event()

    def loop() -> None:
        while not stop.wait(0.02):
            worker.poll(services)

    thread = threading.Thread(target=loop)
    with connect(queued, team, owner) as client:
        activate(client, "EXEC-001", "EXEC-002", "EXEC-003", "EXEC-004")
        thread.start()
        yield client, team
        stop.set()
        thread.join()
        services.shutdown()


def test_a_mission_crosses_the_queue_at_every_decision(
    running: tuple[TestClient, Team],
) -> None:
    client, team = running
    mission = wait(client, create(client))
    assert decide(client, mission, "change", "Menos tarefas, por favor.").status_code == 202
    mission = wait(client, mission["id"])
    assert (mission["status"], mission["plan_version"]) == ("awaiting_approval", 2)
    assert decide(client, mission, "approve").status_code == 202
    assert wait(client, mission["id"])["status"] == "completed"
    assert team.count["report"] == 1


def test_without_a_worker_the_mission_stops_with_a_clear_reason_and_resumes(
    queued: Settings, owner: Account, db: Session
) -> None:
    team = Team()
    with connect(queued, team, owner) as client:
        activate(client, "EXEC-001", "EXEC-002", "EXEC-003", "EXEC-004")
        mission_id = create(client)
        db.execute(update(Mission).values(heartbeat_at=datetime.now(UTC) - timedelta(minutes=2)))
        db.commit()
        mission = client.get(f"/api/v1/missions/{mission_id}").json()
        assert mission["status"] == "interrupted"
        assert "não respondeu" in mission["message"]
        assert client.post(f"/api/v1/missions/{mission_id}/resume", json={}).status_code == 202
        services = build_services(queued, team, executes=True)
        assert worker.poll(services) == 1
        assert wait(client, mission_id)["status"] == "awaiting_approval"
        services.shutdown()


def test_status_page_tells_when_the_worker_is_missing(client: TestClient, queued: Settings) -> None:
    def state() -> str:
        items = client.get("/api/v1/system/status").json()["components"]
        return str(next(item["status"] for item in items if item["id"] == "worker"))

    assert state() == "down"
    stop = threading.Event()
    thread = threading.Thread(target=worker.run, args=(queued, stop))
    thread.start()
    for _ in range(100):
        if state() == "ok":
            break
        time.sleep(0.1)
    assert state() == "ok"
    stop.set()
    thread.join(timeout=10)
    assert not thread.is_alive()


def test_the_default_mode_needs_no_worker(settings: Settings, owner: Account) -> None:
    team = Team()
    with connect(settings, team, owner) as client:
        activate(client, "EXEC-001", "EXEC-002", "EXEC-003", "EXEC-004")
        assert approved(client)["status"] == "completed"
