import json
from dataclasses import replace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.ai.ports import ToolResult
from backend.audit.models import AuditLog, SecurityEvent
from backend.core.errors import Conflict
from backend.identity.models import Role, User
from backend.identity.rbac import VIEWER
from backend.skills import service
from backend.skills.registry import load_skills
from tests.integration.test_agent_runs import (  # noqa: F401
    activate,
    client,
    finish,
    provider,
)
from tests.scripted_provider import ScriptedProvider, answer, calls, fact

REQUEST = "Planejei gastar 1.000 com anúncios e gastei 1.450. A tolerância é de 10%."


def budget(actual: float, *sources: str) -> tuple[str, dict[str, Any]]:
    line = {"category": "Anúncios", "kind": "expense", "planned": 1000, "actual": actual}
    return "budget_analysis", {
        "sources": list(sources) or ["pedido"],
        "currency": "BRL",
        "tolerance_percent": 10,
        "lines": [line],
    }


def ask(client: TestClient, code: str = "EXEC-003") -> dict[str, Any]:
    activate(client, code)
    response = client.post(f"/api/v1/agents/{code}/runs", json={"objective": REQUEST})
    return finish(client, response.json()["id"])


def test_an_agent_uses_a_skill_and_the_version_is_recorded(
    client: TestClient,
    provider: ScriptedProvider,
) -> None:
    provider.replies = [
        calls(budget(1450)),
        answer("Passou 45%.", findings=[fact("Anúncios passaram 45%.", "R1")]),
    ]
    run = ask(client)
    assert run["status"] == "completed", run
    step = run["steps"][0]
    assert (step["label"], step["skill_version"], step["status"]) == (
        "Análise orçamentária",
        load_skills()["budget_analysis"].metadata.version,
        "ok",
    )
    assert step["result"]["result"]["lines"][0]["variance_percent"] == 45
    assert "unverified" not in step["result"]
    offered = {tool.name for tool in provider.requests[0].tools}
    assert "budget_analysis" in offered and "lead_scoring" not in offered

    listed = {item["code"]: item for item in client.get("/api/v1/skills").json()}
    assert len(listed) == 30
    assert (listed["budget_analysis"]["uses"], listed["budget_analysis"]["failures"]) == (1, 0)
    assert [agent["code"] for agent in listed["budget_analysis"]["agents"]] == [
        "EXEC-003",
        "FIN-002",
        "FIN-004",
    ]
    assert [agent["code"] for agent in listed["lead_scoring"]["agents"]] == ["SAL-001", "SAL-003"]


def test_a_calculation_on_invented_numbers_cannot_become_a_fact(
    client: TestClient,
    provider: ScriptedProvider,
) -> None:
    invented = answer("Passou.", findings=[fact("Passou muito.", "R2")])
    guess = {"statement": "Passaria muito.", "kind": "hypothesis", "sources": ["R2"]}
    # A segunda conta cita a primeira, que já nasceu de um número que ninguém informou.
    provider.replies = [
        calls(budget(7777)),
        calls(budget(7777, "R1")),
        invented,
        answer("É uma hipótese.", findings=[guess]),
    ]
    run = ask(client)
    assert run["result"]["summary"] == "É uma hipótese."
    assert run["steps"][0]["result"]["unverified"]["numbers"] == [7777]
    assert run["steps"][1]["result"]["unverified"]["from_premises"] == ["R1"]
    assert "não pode ser fact" in str(provider.requests[3].messages[-1])


def test_skill_errors_are_typed_and_the_agent_continues(
    client: TestClient,
    provider: ScriptedProvider,
) -> None:
    provider.replies = [calls(budget(-1), budget(1450, "R7")), answer()]
    run = ask(client)
    assert run["status"] == "completed"
    assert [step["result"]["code"] for step in run["steps"]] == ["invalid_input", "unknown_source"]
    seen = provider.requests[1].messages[2]
    assert isinstance(seen, ToolResult) and json.loads(seen.output)["error"]["code"]


def test_a_person_can_turn_a_skill_off_and_on(
    client: TestClient,
    provider: ScriptedProvider,
    db: Session,
) -> None:
    path = "/api/v1/agents/EXEC-003/skills/budget_analysis"
    for _ in range(2):
        assert client.put(path, json={"enabled": False}).status_code == 200
    provider.replies = [calls(budget(1450)), answer()]
    run = ask(client)
    assert run["steps"][0]["status"] == "denied"
    assert "budget_analysis" not in {tool.name for tool in provider.requests[0].tools}
    assert db.scalars(select(SecurityEvent.event_type)).all() == ["agent.tool_denied"]
    workspace = client.get("/api/v1/agents/EXEC-003/workspace").json()["capabilities"]
    states = {skill["code"]: skill["enabled"] for skill in workspace["skills"]}
    assert states["budget_analysis"] is False and states["price_comparison"] is True
    agents = client.get("/api/v1/skills/budget_analysis").json()["agents"]
    assert agents[0]["skill_enabled"] is False

    assert client.put(path, json={"enabled": True}).status_code == 200
    provider.replies = [calls(budget(1450)), answer()]
    assert ask(client)["steps"][0]["status"] == "ok"
    events = [e for e in db.scalars(select(AuditLog.event_type)) if e.startswith("agent.skill")]
    assert sorted(events) == ["agent.skill_disabled", "agent.skill_enabled"]


@pytest.mark.parametrize("skill", ["lead_scoring", "nada"])
def test_nobody_can_add_a_skill_the_definition_does_not_have(
    client: TestClient,
    skill: str,
) -> None:
    response = client.put(f"/api/v1/agents/EXEC-003/skills/{skill}", json={"enabled": True})
    assert response.status_code == 404


def test_detail_shows_the_contract_and_the_registered_versions(
    client: TestClient,
    db: Session,
) -> None:
    assert service.sync_versions(db) == 30
    assert service.sync_versions(db) == 0
    detail = client.get("/api/v1/skills/financial_modeling").json()
    assert detail["owner"]["name"] == "Financial Analyst"
    assert detail["versions"][0]["version"] == detail["version"]
    assert detail["input_schema"]["properties"]["periods"]
    assert "## Restrições" in detail["documentation"] and detail["tests"]
    assert client.get("/api/v1/skills/nada").status_code == 404


def test_a_changed_skill_needs_a_new_version(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    service.sync_versions(db)
    skill = load_skills()["price_comparison"]
    changed = replace(skill, fingerprint="0" * 64)
    monkeypatch.setattr(service, "load_skills", lambda: {"price_comparison": changed})
    with pytest.raises(Conflict, match="Aumente `version`"):
        service.sync_versions(db)
    newer = replace(changed, metadata=skill.metadata.model_copy(update={"version": 99}))
    monkeypatch.setattr(service, "load_skills", lambda: {"price_comparison": newer})
    assert service.sync_versions(db) == 1
    assert [row.version for row in service.versions(db, "price_comparison")] == [99, 1]


def test_trying_a_skill_uses_no_ai_and_is_audited(
    client: TestClient,
    provider: ScriptedProvider,
    db: Session,
) -> None:
    _, arguments = budget(1450)
    path = "/api/v1/skills/budget_analysis/try"
    result = client.post(path, json={"arguments": arguments, "text": REQUEST}).json()
    assert result["result"]["needs_attention"] == ["Anúncios"]
    refused = client.post(path, json={"arguments": {}, "text": ""})
    assert refused.status_code == 422 and "sources" in refused.json()["error"]["message"]
    assert provider.requests == []
    assert db.scalars(select(AuditLog.event_type)).all().count("skill.tried") == 1
    listed = {item["code"]: item["uses"] for item in client.get("/api/v1/skills").json()}
    assert listed["budget_analysis"] == 0


def test_viewers_read_but_do_not_run_or_change(
    client: TestClient,
    db: Session,
) -> None:
    user = db.scalars(select(User)).one()
    user.roles = [db.scalars(select(Role).where(Role.code == VIEWER)).one()]
    db.commit()
    assert client.get("/api/v1/skills").status_code == 200
    body = {"arguments": {}, "text": ""}
    assert client.post("/api/v1/skills/budget_analysis/try", json=body).status_code == 403
    change = client.put("/api/v1/agents/EXEC-003/skills/budget_analysis", json={"enabled": False})
    assert change.status_code == 403
