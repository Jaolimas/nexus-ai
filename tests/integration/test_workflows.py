from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from backend.agents.models import AgentRun
from backend.agents.oversight import audit_summary, performance_report, system_status
from backend.audit.models import AuditLog
from backend.core.config import Settings
from backend.organization.models import Agent
from backend.workflows.registry import load_workflows
from tests.conftest import Account
from tests.integration.test_missions import (
    Team,
    connect,
    decide,
    fail,
    plan,
    review,
    states,
    task,
    wait,
)
from tests.scripted_provider import answer, fact

WORKFLOWS = load_workflows()
HIRING = {"role": "Atendimento por chat, remoto", "essentials": "Escrever com clareza"}


@pytest.fixture
def team() -> Team:
    team = Team()
    team.handlers["review"] = lambda data, _: review(*[True] * len(data["criterios_de_aceite"]))
    team.handlers["report"] = lambda *_: answer(
        "Publique a vaga.",
        findings=[
            fact("Os critérios estão prontos.", "T1"),
            {"statement": "Haverá interesse.", "kind": "hypothesis", "sources": []},
        ],
    )
    return team


@pytest.fixture
def client(settings: Settings, team: Team, owner: Account) -> Iterator[TestClient]:
    with connect(settings, team, owner) as test_client:
        yield test_client


def activate(client: TestClient, code: str) -> None:
    assert client.post(f"/api/v1/workflows/{code}/team").status_code == 204


def start(client: TestClient, code: str, answers: dict[str, str]) -> dict[str, Any]:
    response = client.post(f"/api/v1/workflows/{code}/runs", json={"answers": answers})
    assert response.status_code == 202, response.text
    return wait(client, response.json()["id"])


@pytest.mark.parametrize("code", WORKFLOWS)
def test_every_workflow_goes_from_the_form_to_the_report(
    code: str, client: TestClient, team: Team
) -> None:
    template = WORKFLOWS[code]
    path = f"/api/v1/workflows/{code}"
    before = client.get(path).json()
    assert "Falta ativar" in before["problem"] and len(before["inactive"]) == len(template.team)
    answers = {item.id: f"Resposta para {item.label}" for item in template.inputs if item.required}
    assert client.post(f"{path}/runs", json={"answers": answers}).status_code == 409

    activate(client, code)
    assert client.get(path).json()["problem"] is None
    mission = start(client, code, answers)
    # O plano vem do modelo, sem chamar a IA, e espera a pessoa.
    assert mission["status"] == "awaiting_approval" and team.requests == []
    assert mission["workflow"] == {
        "code": code,
        "name": template.name,
        "version": template.version,
    }
    assert [item["agent"]["code"] for item in mission["tasks"]] == [t.agent for t in template.tasks]
    assert decide(client, mission, "approve").status_code == 202
    mission = wait(client, mission["id"])
    assert mission["status"] == "completed", mission["message"]
    assert states(mission) == ["completed"] * len(template.tasks)
    assert team.count["plan"] == team.count["plan_review"] == 0

    report = client.get(f"/api/v1/reports/{mission['id']}").json()
    assert report["author"]["code"] == template.reporter
    assert report["evidence"] == {"fact": 1, "inference": 0, "hypothesis": 1}
    assert all(item["run_id"] for item in report["tasks"])
    assert client.get(path).json()["runs"][0]["id"] == mission["id"]


def test_person_can_ask_the_ceo_to_change_the_plan_of_a_workflow(
    client: TestClient, team: Team
) -> None:
    activate(client, "recruitment")
    for code in ("EXEC-001", "EXEC-002"):
        client.put(f"/api/v1/agents/{code}/status", json={"status": "active"})
    mission = start(client, "recruitment", HIRING)
    jobs = ["EXEC-002", "EXEC-004", "EXEC-002"]
    changed = [task(f"T{n}", agent) for n, agent in enumerate(jobs, start=1)]
    team.handlers["plan"] = lambda *_: plan(changed)
    assert decide(client, mission, "change", "Faça mais curto.").status_code == 202
    mission = wait(client, mission["id"])
    assert mission["plan_version"] == 2 and mission["plan_review"]["approved"]
    asked = next(data for stage, data, _ in team.requests if stage == "plan")
    assert asked["mudancas_pedidas"] == "Faça mais curto." and asked["plano_anterior"]["tasks"]
    assert decide(client, mission, "approve").status_code == 202
    assert wait(client, mission["id"])["status"] == "completed"


def test_optional_failure_is_shown_in_the_report(client: TestClient, team: Team) -> None:
    activate(client, "recruitment")
    usual = team.handlers["task"]
    broken = fail("model_refusal")
    team.handlers["task"] = lambda data, request: (
        broken if data["tarefa"]["key"] == "T4" else usual
    )(data, request)
    mission = start(client, "recruitment", HIRING)
    decide(client, mission, "approve")
    mission = wait(client, mission["id"])
    assert mission["status"] == "partial" and states(mission)[3] == "failed"
    report = client.get(f"/api/v1/reports/{mission['id']}").json()
    assert "T4" in report["message"] and report["tasks"][3]["run_id"] is None
    text_file = client.get(f"/api/v1/reports/{mission['id']}/markdown")
    assert text_file.headers["content-type"].startswith("text/markdown")
    assert "attachment" in text_file.headers["content-disposition"]
    assert "Não concluída." in text_file.text and "## Hipóteses" in text_file.text


def test_resume_needs_the_whole_team_again(client: TestClient, team: Team) -> None:
    activate(client, "recruitment")
    team.once("task", fail("authentication"))
    mission = start(client, "recruitment", HIRING)
    decide(client, mission, "approve")
    mission = wait(client, mission["id"])
    assert mission["status"] == "interrupted"
    path = f"/api/v1/missions/{mission['id']}/resume"
    client.put("/api/v1/agents/HR-004/status", json={"status": "paused"})
    refused = client.post(path, json={})
    assert refused.status_code == 409 and "Training Manager" in refused.text
    activate(client, "recruitment")
    assert client.post(path, json={}).status_code == 202
    assert wait(client, mission["id"])["status"] == "completed"


def test_reports_respect_filters_confidentiality_and_permissions(
    client: TestClient, db: Session
) -> None:
    activate(client, "recruitment")
    mission = start(client, "recruitment", HIRING)
    path = f"/api/v1/reports/{mission['id']}"
    assert client.get("/api/v1/reports").json() == {"items": [], "hidden": 0}
    assert client.get(path).status_code == 404
    decide(client, mission, "approve")
    wait(client, mission["id"])
    listed = client.get("/api/v1/reports", params={"workflow": "recruitment"}).json()
    assert [item["mission_id"] for item in listed["items"]] == [mission["id"]]
    assert client.get("/api/v1/reports", params={"workflow": "outro"}).json()["items"] == []

    db.execute(update(AgentRun).where(AgentRun.purpose == "task").values(confidential=True))
    db.commit()
    assert client.get(path).json()["confidential"] is True
    db.execute(text("DELETE FROM role_permissions WHERE permission_code = 'knowledge.manage'"))
    db.commit()
    assert client.get("/api/v1/reports").json() == {"items": [], "hidden": 1}
    assert client.get(path).status_code == client.get(f"{path}/markdown").status_code == 403

    db.execute(text("DELETE FROM role_permissions WHERE permission_code = 'agents.manage'"))
    db.commit()
    assert client.post("/api/v1/workflows/recruitment/team").status_code == 403
    db.execute(text("DELETE FROM role_permissions WHERE permission_code = 'agents.run'"))
    db.commit()
    for address in ("/api/v1/reports", path, "/api/v1/workflows"):
        assert client.get(address).status_code == 403
    client.cookies.clear()
    assert client.get("/api/v1/reports").status_code == 401


def test_workflow_requests_are_checked_and_activation_is_audited(
    client: TestClient, db: Session
) -> None:
    assert client.get("/api/v1/workflows/inexistente").status_code == 404
    activate(client, "recruitment")
    activated = select(AuditLog).where(AuditLog.event_type == "agent.activated")
    assert len(db.scalars(activated).all()) == len(WORKFLOWS["recruitment"].team)
    path = "/api/v1/workflows/recruitment/runs"
    missing = client.post(path, json={"answers": {"role": "Atendimento"}})
    assert missing.status_code == 422 and "Preencha o campo" in missing.text
    unknown = client.post(path, json={"answers": HIRING | {"tasks": "todas"}})
    assert unknown.status_code == 422
    listed = {item["code"]: item for item in client.get("/api/v1/workflows").json()}
    assert len(listed) == 8 and listed["recruitment"]["inactive"] == 0
    assert listed["recruitment"]["runs"] == 0


def test_oversight_tools_count_without_exposing_content(
    client: TestClient, team: Team, db: Session
) -> None:
    from datetime import UTC, datetime, timedelta

    activate(client, "recruitment")
    mission = start(client, "recruitment", HIRING)
    decide(client, mission, "approve")
    wait(client, mission["id"])
    organization_id = db.scalar(select(Agent.organization_id).limit(1))
    assert organization_id is not None
    since = datetime.now(UTC) - timedelta(days=1)
    audit = audit_summary(db, organization_id, since)
    counted = {item["event"]: item["count"] for item in audit["events"]}
    assert counted["agent.activated"] == 5 and counted["mission.created"] == 1
    status = system_status(db, organization_id, since)
    assert status["database"]["schema"] == "0010" and status["open_missions"] == 0
    performance = performance_report(db, organization_id, since)
    assert performance["agents"]
    everything = f"{audit}{status}{performance}"
    assert "Escrever com clareza" not in everything and "Publique a vaga" not in everything
