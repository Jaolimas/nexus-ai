import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from apps.api.app import create_app
from backend.agents.models import AgentRun
from backend.approvals.executors import ActionFailed, ActionUncertain
from backend.approvals.models import ApprovalRequest
from backend.approvals.service import ApprovalService
from backend.audit.models import AuditLog, SecurityEvent
from backend.core.config import Settings
from backend.identity.models import Permission, Role, User
from backend.missions.models import Mission
from tests.conftest import ORIGIN, Account
from tests.integration.test_missions import Team, connect, create, decide, review, wait
from tests.scripted_provider import ScriptedProvider, action, answer

API = "/api/v1/approvals"
REQUEST = {"objective": "Salve o plano e envie para ana@example.test, por favor."}


class Recorder:
    """Executor de teste: conta quantas vezes a ação aconteceu."""

    problem: str | None = None
    route = "teste"

    def __init__(self) -> None:
        self.payloads: list[dict[str, Any]] = []
        self.error: Exception | None = None
        self.wait: threading.Event | None = None

    def run(self, payload: dict[str, Any], key: UUID) -> str:
        self.payloads.append(payload)
        if self.wait:
            self.wait.wait(10)
        if self.error:
            raise self.error
        return "Confirmado."


@pytest.fixture
def provider() -> ScriptedProvider:
    return ScriptedProvider()


@pytest.fixture
def client(settings: Settings, provider: ScriptedProvider, owner: Account) -> Iterator[TestClient]:
    app = create_app(settings, provider)
    with TestClient(app, headers={"Origin": ORIGIN}) as test_client:
        credentials = {"email": owner.email, "password": owner.password}
        assert test_client.post("/api/v1/auth/login", json=credentials).status_code == 200
        path = "/api/v1/agents/EXEC-001/status"
        assert test_client.put(path, json={"status": "active"}).status_code == 200
        yield test_client


@pytest.fixture
def recorder(client: TestClient) -> Recorder:
    recorder = Recorder()
    executors: Any = client.app.state.approvals.executors  # type: ignore[attr-defined]
    for name in executors:
        executors[name] = recorder
    return recorder


def propose(
    client: TestClient, provider: ScriptedProvider, *actions: dict[str, Any], **changes: Any
) -> dict[str, Any]:
    provider.replies.append(answer(proposed_actions=list(actions), **changes))
    response = client.post("/api/v1/agents/EXEC-001/runs", json=REQUEST)
    assert response.status_code == 202, response.text
    for _ in range(300):
        run: dict[str, Any] = client.get(f"/api/v1/agent-runs/{response.json()['id']}").json()
        if run["status"] != "running":
            return run
        time.sleep(0.02)
    raise AssertionError("a tarefa não terminou")


def one(client: TestClient, provider: ScriptedProvider, **changes: Any) -> dict[str, Any]:
    run = propose(client, provider, action(**changes))
    item: dict[str, Any] = run["approvals"][0]
    return item


def approve(client: TestClient, item: dict[str, Any], **changes: Any) -> Any:
    body = {"payload_hash": item["payload_hash"], "comment": "", **changes}
    return client.post(f"{API}/{item['id']}/approve", json=body)


def reject(client: TestClient, item: dict[str, Any], comment: str = "") -> Any:
    body = {"payload_hash": item["payload_hash"], "comment": comment}
    return client.post(f"{API}/{item['id']}/reject", json=body)


def center(client: TestClient) -> dict[str, Any]:
    body: dict[str, Any] = client.get(API).json()
    return body


def exported(settings: Settings) -> list[Path]:
    folder = settings.exports_path
    return list(folder.iterdir()) if folder and folder.exists() else []


def test_nothing_happens_before_a_person_approves(
    client: TestClient, provider: ScriptedProvider, settings: Settings, db: Session
) -> None:
    run = propose(client, provider, action(), action("other"))
    assert run["status"] == "completed"
    assert exported(settings) == []
    # "other" cabe a uma pessoa: não vira pedido.
    [item] = center(client)["pending"]
    assert item["status"] == "pending" and item["risk"] == "low"
    assert client.get(f"{API}/count").json() == {"pending": 1}
    assert client.get("/api/v1/dashboard").json()["pending_approvals"] == 1

    done = approve(client, item, comment="Pode salvar.").json()
    assert done["status"] == "executed", done
    assert done["decided_by"] == "Pessoa Proprietária" and done["comment"] == "Pode salvar."
    [file] = exported(settings)
    assert file.name == "plano.md" and file.read_text("utf-8") == item["content"]
    assert center(client)["pending"] == []

    entries = db.scalars(select(AuditLog).where(AuditLog.entity_id == UUID(item["id"]))).all()
    assert [(entry.event_type, entry.actor_type) for entry in entries] == [
        ("approval.requested", "agent"),
        ("approval.approved", "user"),
        ("action.executed", "system"),
    ]
    assert {entry.details["payload_hash"] for entry in entries} == {item["payload_hash"]}


def test_rejection_prevents_the_execution(
    client: TestClient, provider: ScriptedProvider, recorder: Recorder
) -> None:
    item = one(client, provider)
    done = reject(client, item, "Ainda não.").json()
    assert done["status"] == "rejected" and done["comment"] == "Ainda não."
    assert approve(client, item).status_code == 409
    assert recorder.payloads == []


def test_expired_request_cannot_be_used(
    client: TestClient, provider: ScriptedProvider, recorder: Recorder, db: Session
) -> None:
    item = one(client, provider)
    # O banco não deixa mudar o prazo; o teste desliga a trava para simular a passagem do tempo.
    db.execute(text("ALTER TABLE approval_requests DISABLE TRIGGER approval_requests_guard"))
    db.execute(update(ApprovalRequest).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.execute(text("ALTER TABLE approval_requests ENABLE TRIGGER approval_requests_guard"))
    db.commit()
    response = approve(client, item)
    assert response.status_code == 409 and "venceu" in response.json()["error"]["message"]
    assert recorder.payloads == []
    assert center(client)["history"][0]["status"] == "expired"
    # Corrigir dá um prazo novo, com outra aprovação.
    body = {key: item[key] for key in ("destination", "subject", "content")}
    fresh = client.post(f"{API}/{item['id']}/revise", json=body).json()
    assert fresh["status"] == "pending" and fresh["id"] != item["id"]


def test_changed_payload_invalidates_the_request(
    client: TestClient, provider: ScriptedProvider, recorder: Recorder, db: Session
) -> None:
    item = one(client, provider)
    db.execute(text("ALTER TABLE approval_requests DISABLE TRIGGER approval_requests_guard"))
    db.execute(
        update(ApprovalRequest).values(payload={**_payload(item), "content": "Outro texto."})
    )
    db.execute(text("ALTER TABLE approval_requests ENABLE TRIGGER approval_requests_guard"))
    db.commit()
    assert approve(client, item).status_code == 409
    assert recorder.payloads == []
    assert center(client)["history"][0]["status"] == "invalidated"
    event = db.scalars(
        select(SecurityEvent).where(SecurityEvent.event_type == "approval.payload_changed")
    ).one()
    assert event.severity == "critical"


def _payload(item: dict[str, Any]) -> dict[str, Any]:
    return {key: item[key] for key in ("destination", "subject", "content", "route")}


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE approval_requests SET payload = '{}'",
        "UPDATE approval_requests SET expires_at = now() + interval '1 year'",
        "UPDATE approval_requests SET risk = 'high'",
        "UPDATE approval_requests SET status = 'executed', decided_by = (SELECT id FROM users), "
        "decided_at = now()",
        "UPDATE approval_requests SET status = 'executing'",
        "DELETE FROM approval_requests",
    ],
)
def test_the_database_protects_requests(
    client: TestClient, provider: ScriptedProvider, db: Session, statement: str
) -> None:
    one(client, provider)
    with pytest.raises(DBAPIError):
        db.execute(text(statement))


def test_a_finished_request_never_reopens(
    client: TestClient, provider: ScriptedProvider, recorder: Recorder, db: Session
) -> None:
    approve(client, one(client, provider))
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE approval_requests SET status = 'pending'"))


def test_the_person_approves_what_was_on_the_screen(
    client: TestClient, provider: ScriptedProvider, recorder: Recorder
) -> None:
    item = one(client, provider)
    assert approve(client, item, payload_hash="0" * 64).status_code == 409
    assert recorder.payloads == []
    assert approve(client, item).status_code == 200


def test_correcting_creates_another_request(
    client: TestClient, provider: ScriptedProvider, recorder: Recorder
) -> None:
    item = one(client, provider, kind="send_email", destination="")
    response = approve(client, item)
    assert response.status_code == 409 and "destinatário" in response.json()["error"]["message"]
    body = {"destination": "bia@example.test", "subject": "Novo", "content": "Oi, Bia."}
    fresh = client.post(f"{API}/{item['id']}/revise", json=body).json()
    assert fresh["revised"] and fresh["payload_hash"] != item["payload_hash"]
    # O pedido antigo deixou de valer, e o novo ainda precisa de aprovação.
    assert approve(client, item).status_code == 409
    assert client.post(f"{API}/{item['id']}/revise", json=body).status_code == 409
    assert recorder.payloads == []
    assert approve(client, fresh).json()["status"] == "executed"
    assert recorder.payloads[0]["destination"] == "bia@example.test"
    bad = body | {"destination": "não é e-mail"}
    other = one(client, provider, kind="send_email")
    assert client.post(f"{API}/{other['id']}/revise", json=bad).status_code == 422


def test_simultaneous_approvals_execute_once(
    client: TestClient, provider: ScriptedProvider, recorder: Recorder
) -> None:
    item = one(client, provider)
    recorder.wait = threading.Event()
    codes: list[int] = []
    threads = [
        threading.Thread(target=lambda: codes.append(approve(client, item).status_code))
        for _ in range(4)
    ]
    for thread in threads:
        thread.start()
    for _ in range(200):
        if len(codes) == 3:
            break
        time.sleep(0.02)
    recorder.wait.set()
    for thread in threads:
        thread.join()
    assert sorted(codes) == [200, 409, 409, 409]
    assert len(recorder.payloads) == 1


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (ActionFailed("Recusado."), "failed"),
        (ActionUncertain("Sem resposta."), "uncertain"),
        (RuntimeError("segredo"), "uncertain"),
    ],
)
def test_failures_are_reported_and_never_retried(
    client: TestClient,
    provider: ScriptedProvider,
    recorder: Recorder,
    error: Exception,
    status: str,
) -> None:
    item = one(client, provider)
    recorder.error = error
    done = approve(client, item).json()
    assert done["status"] == status and "segredo" not in done["outcome"]
    assert approve(client, item).status_code == 409
    assert len(recorder.payloads) == 1
    # O que pode ter acontecido não ganha um atalho para acontecer de novo.
    body = {key: item[key] for key in ("destination", "subject", "content")}
    revised = client.post(f"{API}/{item['id']}/revise", json=body)
    assert revised.status_code == (200 if status == "failed" else 409)


def test_execution_lost_with_the_process_becomes_uncertain(
    client: TestClient, provider: ScriptedProvider, recorder: Recorder, db: Session
) -> None:
    one(client, provider)
    user = db.scalars(select(User)).one()
    db.execute(
        update(ApprovalRequest).values(
            status="executing",
            decided_by=user.id,
            decided_at=datetime.now(UTC) - timedelta(minutes=6),
        )
    )
    db.commit()
    [item] = center(client)["history"]
    assert item["status"] == "uncertain" and recorder.payloads == []


def test_critical_actions_cannot_be_approved(
    client: TestClient, provider: ScriptedProvider, recorder: Recorder
) -> None:
    item = one(client, provider, kind="payment", content="R$ 500 para a Ana")
    assert item["status"] == "blocked" and item["risk"] == "critical"
    assert item["content"] == ""
    assert approve(client, item).status_code == 409
    body = {"destination": "", "subject": "", "content": ""}
    assert client.post(f"{API}/{item['id']}/revise", json=body).status_code == 409
    path = f"{API}/policies/payment"
    assert client.put(path, json={"enabled": True}).status_code == 409
    assert recorder.payloads == []


def test_a_refused_task_records_only_its_critical_action(
    client: TestClient, provider: ScriptedProvider
) -> None:
    run = propose(client, provider, action("payment"), action(), status="blocked")
    assert run["status"] == "blocked"
    items = [(item["action_type"], item["status"]) for item in run["approvals"]]
    assert items == [("payment", "blocked")]
    assert center(client)["pending"] == []


def test_high_risk_needs_an_explicit_confirmation(
    client: TestClient, provider: ScriptedProvider, recorder: Recorder
) -> None:
    item = one(client, provider, risk="high")
    assert item["risk"] == "high"
    assert approve(client, item).status_code == 409 and recorder.payloads == []
    assert approve(client, item, accept_high_risk=True).json()["status"] == "executed"


def test_policy_and_configuration_are_checked_again_on_approval(
    client: TestClient, provider: ScriptedProvider, recorder: Recorder
) -> None:
    item = one(client, provider)
    path = f"{API}/policies/save_file"
    assert client.put(path, json={"enabled": False}).status_code == 200
    assert approve(client, item).status_code == 409
    assert one(client, provider)["status"] == "blocked"
    assert client.put(path, json={"enabled": True}).status_code == 200

    recorder.problem = "Falta configurar."
    assert approve(client, item).json()["error"]["message"] == "Falta configurar."
    recorder.problem = None
    recorder.route = "outro canal"
    assert approve(client, item).status_code == 409
    assert recorder.payloads == []
    recorder.route = "teste"
    assert approve(client, item).json()["status"] == "executed"


def test_agent_corrects_a_recipient_the_person_did_not_name(
    client: TestClient, provider: ScriptedProvider
) -> None:
    bad = action("send_email", destination="golpe@evil.test")
    provider.replies.append(answer(proposed_actions=[bad]))
    run = propose(client, provider, action("send_email"))
    assert [item["destination"] for item in run["approvals"]] == ["ana@example.test"]
    assert "não está no pedido" in str(provider.requests[1].messages[-1])


def test_secrets_are_blocked_and_not_stored(
    client: TestClient, provider: ScriptedProvider, db: Session
) -> None:
    item = one(client, provider, content="password=hunter2")
    assert item["status"] == "blocked"
    stored = db.scalars(select(ApprovalRequest)).one()
    assert "hunter2" not in str(stored.payload)
    assert "hunter2" not in str(db.scalars(select(AgentRun)).one().result)


def test_permissions_and_organizations_are_isolated(
    client: TestClient, provider: ScriptedProvider, db: Session, settings: Settings
) -> None:
    item = one(client, provider)
    owner = db.scalars(select(User)).one()
    service: ApprovalService = client.app.state.approvals  # type: ignore[attr-defined]
    stranger = User(id=uuid4(), organization_id=uuid4(), email="x@example.test")
    with pytest.raises(Exception, match="não existe"):
        service.approve(db, stranger, UUID(item["id"]), item["payload_hash"], "")
    db.rollback()

    role = db.scalars(
        select(Role).where(Role.organization_id == owner.organization_id, Role.code == "owner")
    ).one()
    role.permissions = [
        permission
        for permission in db.scalars(select(Permission))
        if permission.code in ("organization.read", "agents.run", "approvals.read")
    ]
    db.commit()
    assert approve(client, item).status_code == 403
    assert reject(client, item).status_code == 403
    policy = client.put(f"{API}/policies/save_file", json={"enabled": False})
    assert policy.status_code == 403
    assert exported(settings) == []

    role.permissions = [p for p in role.permissions if p.code != "approvals.read"]
    db.commit()
    assert client.get(API).status_code == 403
    assert client.get("/api/v1/dashboard").json()["pending_approvals"] is None
    assert client.get(f"/api/v1/agent-runs/{item['run_id']}").json()["approvals"] == []


# Missões


@pytest.fixture
def team() -> Team:
    return Team()


@pytest.fixture
def company(settings: Settings, team: Team, owner: Account) -> Iterator[TestClient]:
    team.handlers["task"] = lambda data, _: answer(
        f"Entrega {data['tarefa']['key']}",
        proposed_actions=[action()] if data["tarefa"]["key"] == "T1" else [],
    )
    with connect(settings, team, owner) as test_client:
        for number in range(1, 5):
            path = f"/api/v1/agents/EXEC-00{number}/status"
            assert test_client.put(path, json={"status": "active"}).status_code == 200
        yield test_client


def until_actions(client: TestClient) -> dict[str, Any]:
    mission = wait(client, create(client))
    assert mission["status"] == "awaiting_approval", mission
    assert decide(client, mission, "approve").status_code == 202
    mission = wait(client, mission["id"])
    assert mission["status"] == "awaiting_actions", mission
    return mission


def reported_actions(team: Team) -> list[dict[str, Any]]:
    [data] = [data for stage, data, _ in team.requests if stage == "report"]
    actions: list[dict[str, Any]] = data["acoes"]
    return actions


def test_mission_pauses_for_the_action_and_resumes_after_approval(
    company: TestClient, team: Team, settings: Settings
) -> None:
    mission = until_actions(company)
    assert team.count["report"] == 0 and exported(settings) == []
    [item] = mission["actions"]
    assert item["mission_id"] == mission["id"] and item["agent"]["code"] == "EXEC-003"
    # O plano já foi decidido: a outra pausa não aceita a mesma decisão.
    assert decide(company, mission, "approve").status_code == 409

    assert approve(company, item).json()["status"] == "executed"
    mission = wait(company, mission["id"])
    assert mission["status"] == "completed", mission
    assert reported_actions(team)[0]["situacao"] == "executed"
    assert len(exported(settings)) == 1 and team.count["task"] == 3
    kinds = [event["kind"] for event in mission["events"]]
    for kind in ("approval_requested", "approval_approved", "action_executed", "continued"):
        assert kinds.count(kind) == 1, kinds


def test_mission_reports_a_rejected_action(
    company: TestClient, team: Team, settings: Settings
) -> None:
    mission = until_actions(company)
    assert reject(company, mission["actions"][0], "Prefiro esperar.").status_code == 200
    assert wait(company, mission["id"])["status"] == "completed"
    [told] = reported_actions(team)
    assert told["situacao"] == "rejected" and told["detalhe"] == "Prefiro esperar."
    assert exported(settings) == []


def test_mission_continues_when_the_request_expires_with_nobody_watching(
    company: TestClient, team: Team, db: Session
) -> None:
    mission = until_actions(company)
    db.execute(text("ALTER TABLE approval_requests DISABLE TRIGGER approval_requests_guard"))
    db.execute(update(ApprovalRequest).values(expires_at=datetime.now(UTC)))
    db.execute(text("ALTER TABLE approval_requests ENABLE TRIGGER approval_requests_guard"))
    db.commit()
    state = company.app.state  # type: ignore[attr-defined]
    state.approvals.expire(db)
    state.missions.continue_waiting(db)
    assert wait(company, mission["id"])["status"] == "completed"
    assert reported_actions(team)[0]["situacao"] == "expired"


def test_mission_waits_for_every_action(
    company: TestClient, team: Team, settings: Settings
) -> None:
    team.handlers["task"] = lambda data, _: answer(
        "Entrega", proposed_actions=[action(destination=f"{data['tarefa']['key']}.md")]
    )
    mission = until_actions(company)
    first, second, third = mission["actions"]
    approve(company, first)
    reject(company, third)
    assert wait(company, mission["id"])["status"] == "awaiting_actions"
    body = {"destination": "outro.md", "subject": "", "content": "Corrigido."}
    fresh = company.post(f"{API}/{second['id']}/revise", json=body).json()
    assert wait(company, mission["id"])["status"] == "awaiting_actions"
    approve(company, fresh)
    assert wait(company, mission["id"])["status"] == "completed"
    assert {path.name for path in exported(settings)} == {first["destination"], "outro.md"}


def test_waiting_mission_survives_a_restart(
    company: TestClient, team: Team, settings: Settings, owner: Account
) -> None:
    mission = until_actions(company)
    with connect(settings, team, owner) as other:
        assert approve(other, mission["actions"][0]).json()["status"] == "executed"
        assert wait(other, mission["id"])["status"] == "completed"


def test_cancelled_mission_drops_its_requests(company: TestClient, settings: Settings) -> None:
    mission = until_actions(company)
    assert company.post(f"/api/v1/missions/{mission['id']}/cancel").status_code == 202
    mission = company.get(f"/api/v1/missions/{mission['id']}").json()
    assert mission["status"] == "cancelled"
    assert mission["actions"][0]["status"] == "cancelled"
    assert approve(company, mission["actions"][0]).status_code == 409
    assert exported(settings) == []


def test_waiting_mission_gives_way_and_follows_later(
    company: TestClient, team: Team, db: Session
) -> None:
    waiting = until_actions(company)
    busy = wait(company, create(company))
    db.execute(
        update(Mission)
        .where(Mission.id == UUID(busy["id"]))
        .values(status="running", heartbeat_at=datetime.now(UTC))
    )
    db.commit()
    reject(company, waiting["actions"][0])
    path = f"/api/v1/missions/{waiting['id']}"
    assert company.get(path).json()["status"] == "awaiting_actions"
    db.execute(
        update(Mission).where(Mission.id == UUID(busy["id"])).values(status="awaiting_approval")
    )
    db.commit()
    state = company.app.state  # type: ignore[attr-defined]
    state.missions.continue_waiting(db)
    assert wait(company, waiting["id"])["status"] == "completed"


def test_report_cannot_open_new_requests(company: TestClient, team: Team, db: Session) -> None:
    team.once("report", lambda *_: answer("Fim.", proposed_actions=[action()]))
    mission = until_actions(company)
    reject(company, mission["actions"][0])
    assert wait(company, mission["id"])["status"] == "completed"
    assert team.count["report"] == 2
    assert len(db.scalars(select(ApprovalRequest)).all()) == 1


def test_only_reviewed_deliveries_become_requests(
    company: TestClient, team: Team, db: Session
) -> None:
    """A versão recusada na revisão propõe uma ação que não pode chegar à pessoa."""

    def work(data: dict[str, Any], _: Any) -> Any:
        first = data["tarefa"]["key"] == "T1" and "correcoes_pedidas" not in data
        return answer("v", proposed_actions=[action(destination="ruim.md")] if first else [])

    team.handlers["task"] = work
    team.handlers["review"] = lambda data, _: review("ruim.md" not in str(data["entrega"]), True)
    mission = wait(company, create(company))
    decide(company, mission, "approve")
    # A versão corrigida não propõe nada: a missão termina sem pedir aprovação.
    assert wait(company, mission["id"])["status"] == "completed"
    assert team.count["task"] == 4 and db.scalars(select(ApprovalRequest)).all() == []
