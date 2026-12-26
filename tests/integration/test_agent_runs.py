import json
import threading
import time
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from apps.api.app import create_app
from backend.agents.definition import load_registry
from backend.agents.models import AgentRun, AgentRunStep, LlmUsage
from backend.ai.ports import ModelError, ModelRequest, ModelResponse, TokenUsage, ToolResult
from backend.audit.models import AuditLog, SecurityEvent
from backend.core.config import Settings
from backend.identity.models import Permission, Role, User
from backend.identity.rbac import VIEWER
from backend.organization.models import Agent
from tests.conftest import ORIGIN, Account
from tests.scripted_provider import ScriptedProvider, answer, calls, fact

TASK = {"objective": "Avalie a situação atual da empresa."}


@pytest.fixture
def provider() -> ScriptedProvider:
    return ScriptedProvider()


@pytest.fixture
def client(settings: Settings, provider: ScriptedProvider, owner: Account) -> Iterator[TestClient]:
    app = create_app(settings, provider)
    app.state.agents._runtime._retry_seconds = 0
    with TestClient(app, headers={"Origin": ORIGIN}) as test_client:
        credentials = {"email": owner.email, "password": owner.password}
        assert test_client.post("/api/v1/auth/login", json=credentials).status_code == 200
        yield test_client


def activate(client: TestClient, *codes: str) -> None:
    for code in codes:
        response = client.put(f"/api/v1/agents/{code}/status", json={"status": "active"})
        assert response.status_code == 200, response.text


def start(client: TestClient, code: str = "EXEC-001") -> str:
    response = client.post(f"/api/v1/agents/{code}/runs", json=TASK)
    assert response.status_code == 202, response.text
    return str(response.json()["id"])


def finish(client: TestClient, run_id: str) -> dict[str, Any]:
    for _ in range(200):
        run: dict[str, Any] = client.get(f"/api/v1/agent-runs/{run_id}").json()
        if run["status"] != "running":
            return run
        time.sleep(0.05)
    raise AssertionError("a execução não terminou")


def run(client: TestClient, code: str = "EXEC-001") -> dict[str, Any]:
    activate(client, code)
    return finish(client, start(client, code))


def test_agent_consults_real_data_and_everything_is_recorded(
    client: TestClient, provider: ScriptedProvider, db: Session
) -> None:
    provider.replies = [
        calls(("organization_overview", {}), ("calculator", {"expression": "4 + 43"})),
        answer("São 47 cargos.", findings=[fact("Há 47 cargos.", "R1", "R2")]),
    ]
    result = run(client)
    assert result["status"] == "completed", result
    assert result["result"]["summary"] == "São 47 cargos."
    assert [step["tool"] for step in result["steps"]] == ["organization_overview", "calculator"]
    assert result["steps"][1]["result"]["result"] == "47"
    assert Decimal(result["estimated_cost_usd"]) == Decimal("0.014")

    tool_message = provider.requests[1].messages[2]
    assert isinstance(tool_message, ToolResult)
    seen = json.loads(tool_message.output)
    assert seen["ref"] == "R1" and len(seen["data"]) == 10
    events = db.scalars(select(AuditLog.event_type)).all()
    assert {"agent.activated", "agent.run_started", "agent.run_finished"} <= set(events)
    assert len(db.scalars(select(LlmUsage)).all()) == 2


def test_ceo_delegates_and_pays_for_it(client: TestClient, provider: ScriptedProvider) -> None:
    objective = "Quanto gastamos com IA nos últimos 30 dias?"
    provider.replies = [
        calls(("delegate_task", {"agent_code": "EXEC-003", "objective": objective})),
        calls(("ai_costs", {"days": 30})),
        answer("Gasto baixo.", findings=[fact("O gasto é baixo.", "R1")]),
        answer("O CFO confirma gasto baixo.", findings=[fact("Gasto baixo.", "R1")]),
    ]
    activate(client, "EXEC-001", "EXEC-003")
    parent = finish(client, start(client))
    assert parent["status"] == "completed", parent
    assert Decimal(parent["estimated_cost_usd"]) == Decimal("0.028")
    child = client.get(f"/api/v1/agent-runs/{parent['steps'][0]['child_run_id']}").json()
    assert child["agent"]["code"] == "EXEC-003"
    assert (child["parent_run_id"], child["estimated_cost_usd"]) == (parent["id"], None)
    listed = client.get("/api/v1/agent-runs").json()
    assert [item["id"] for item in listed] == [parent["id"]]


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        ("EXEC-004", "subordinado direto"),
        ("EXEC-001", "subordinado direto"),
        ("EXEC-002", "ainda não está em atividade"),
        ("MKT-001", "ainda não está em atividade"),
    ],
)
def test_delegation_respects_the_hierarchy(
    client: TestClient, provider: ScriptedProvider, target: str, expected: str
) -> None:
    arguments = {"agent_code": target, "objective": "Prepare um resumo."}
    provider.replies = [calls(("delegate_task", arguments)), answer()]
    result = run(client)
    assert expected in result["steps"][0]["result"]
    assert result["steps"][0]["child_run_id"] is None


def test_tools_outside_the_allowlist_are_denied(
    client: TestClient, provider: ScriptedProvider, db: Session
) -> None:
    provider.replies = [calls(("ai_costs", {"days": 7}), ("send_money", {"value": 1})), answer()]
    result = run(client)
    assert [step["status"] for step in result["steps"]] == ["denied", "denied"]
    assert db.scalars(select(SecurityEvent.event_type)).all().count("agent.tool_denied") == 2


def test_agent_never_exceeds_the_permissions_of_who_asked(
    client: TestClient, provider: ScriptedProvider, db: Session
) -> None:
    activate(client, "EXEC-003")
    role = db.scalars(select(Role).where(Role.code == "owner")).one()
    role.permissions = [item for item in role.permissions if item.code != "usage.read"]
    db.commit()
    provider.replies = [calls(("ai_costs", {"days": 7})), answer()]
    result = finish(client, start(client, "EXEC-003"))
    assert result["steps"][0]["status"] == "denied"


@pytest.mark.parametrize("sources", [[], ["R9"]])
def test_facts_need_a_real_source(
    client: TestClient, provider: ScriptedProvider, sources: list[str]
) -> None:
    invented = answer(findings=[fact("Receita de um milhão.", *sources)])
    provider.replies = [invented, answer("Não há dados de receita.")]
    assert run(client)["result"]["summary"] == "Não há dados de receita."

    provider.replies = [invented, invented]
    result = finish(client, start(client))
    assert (result["status"], result["result"]) == ("failed", None)


def test_malformed_answer_is_discarded_and_retried_once(
    client: TestClient, provider: ScriptedProvider
) -> None:
    broken = replace(answer(), malformed=True)
    provider.replies = [broken, answer()]
    assert run(client)["status"] == "completed"
    assert len(provider.requests[1].messages) == 1
    provider.replies = [broken, broken]
    assert finish(client, start(client))["status"] == "failed"


def test_bad_arguments_are_explained_and_the_agent_continues(
    client: TestClient, provider: ScriptedProvider
) -> None:
    provider.replies = [
        calls(("calculator", {"expression": "__import__('os')"}), ("agent_profile", {"x": 1})),
        answer(),
    ]
    result = run(client)
    assert result["status"] == "completed"
    assert [step["status"] for step in result["steps"]] == ["error", "error"]


def test_failures_are_retried_only_when_it_helps(
    client: TestClient, provider: ScriptedProvider, db: Session
) -> None:
    provider.replies = [ModelError("provider_error", "Instável.", retryable=True), answer()]
    assert run(client)["status"] == "completed"
    provider.replies = [ModelError("provider_auth", "Chave recusada.")]
    result = finish(client, start(client))
    assert (result["status"], result["error_message"]) == ("failed", "Chave recusada.")
    statuses = db.scalars(select(LlmUsage.status).order_by(LlmUsage.created_at)).all()
    assert statuses == ["error", "ok", "error"]


def test_task_stops_at_its_cost_limit(client: TestClient, provider: ScriptedProvider) -> None:
    expensive = TokenUsage(input_tokens=1000, output_tokens=74_500)
    provider.replies = [calls(("organization_overview", {}), usage=expensive)]
    result = run(client)
    assert (result["status"], len(provider.requests)) == ("failed", 1)
    assert "limite de custo" in result["error_message"]


def test_daily_budget_blocks_new_tasks(
    client: TestClient, provider: ScriptedProvider, db: Session
) -> None:
    provider.replies = [answer()]
    run(client)
    db.execute(update(LlmUsage).values(estimated_cost=Decimal("2")))
    db.commit()
    response = client.post("/api/v1/agents/EXEC-001/runs", json=TASK)
    assert response.status_code == 409 and "24 horas" in response.text


def test_last_iteration_forces_a_conclusion(client: TestClient, provider: ScriptedProvider) -> None:
    provider.replies = [calls(("agent_profile", {"code": "EXEC-001"})) for _ in range(7)]
    provider.replies.append(answer())
    assert run(client)["status"] == "completed"
    assert [request.allow_tools for request in provider.requests] == [True] * 7 + [False]


class Gate:
    """Segura o modelo no meio da resposta para o teste agir durante a execução."""

    def __init__(self) -> None:
        self.entered = threading.Event()
        self.release = threading.Event()

    def __call__(self, _: ModelRequest) -> ModelResponse:
        self.entered.set()
        assert self.release.wait(10)
        return calls(("organization_overview", {}))


@pytest.mark.parametrize("how", ["cancel", "pause"])
def test_a_person_can_stop_a_running_task(
    client: TestClient, provider: ScriptedProvider, how: str
) -> None:
    gate = Gate()
    provider.replies = [gate]
    activate(client, "EXEC-001")
    run_id = start(client)
    assert gate.entered.wait(10)
    if how == "cancel":
        assert client.post(f"/api/v1/agent-runs/{run_id}/cancel").status_code == 202
    else:
        client.put("/api/v1/agents/EXEC-001/status", json={"status": "paused"})
    gate.release.set()
    assert finish(client, run_id)["status"] == "cancelled"
    assert len(provider.requests) == 1
    assert client.post(f"/api/v1/agent-runs/{run_id}/cancel").status_code == 409


def test_concurrency_is_limited_and_shutdown_closes_runs(
    client: TestClient, provider: ScriptedProvider, db: Session
) -> None:
    gate = Gate()
    provider.replies = [gate, gate, gate]
    activate(client, "EXEC-001")
    ids = [start(client) for _ in range(3)]
    assert client.post("/api/v1/agents/EXEC-001/runs", json=TASK).status_code == 429
    client.app.state.agents.shutdown()  # type: ignore[attr-defined]
    gate.release.set()
    for run_id in ids:
        result = finish(client, run_id)
        assert "encerrada" in result["error_message"]
    db.execute(
        update(AgentRun)
        .where(AgentRun.id == ids[0])
        .values(
            status="running",
            finished_at=None,
            error_message=None,
            deadline_at=datetime.now(UTC) - timedelta(minutes=5),
        )
    )
    db.commit()
    assert finish(client, ids[0])["status"] == "failed"


def test_planned_undefined_and_unconfigured_agents_cannot_work(
    client: TestClient, settings: Settings, owner: Account, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert client.post("/api/v1/agents/EXEC-001/runs", json=TASK).status_code == 409
    monkeypatch.delitem(load_registry(), "MKT-001")
    undefined = client.put("/api/v1/agents/MKT-001/status", json={"status": "active"})
    assert undefined.status_code == 409
    paused = client.put("/api/v1/agents/EXEC-001/status", json={"status": "paused"})
    assert paused.status_code == 409
    short = client.post("/api/v1/agents/EXEC-001/runs", json={"objective": "  oi  "})
    assert short.status_code == 422

    with TestClient(create_app(settings), headers={"Origin": ORIGIN}) as unconfigured:
        unconfigured.cookies = client.cookies
        response = unconfigured.put("/api/v1/agents/EXEC-001/status", json={"status": "active"})
        assert response.status_code == 503 and "ANTHROPIC_API_KEY" in response.text
        workspace = unconfigured.get("/api/v1/agents/EXEC-001/workspace").json()
        assert workspace["capabilities"]["tools"] and "ANTHROPIC_API_KEY" in workspace["ai_problem"]


def test_unknown_price_means_no_execution(settings: Settings, provider: ScriptedProvider) -> None:
    changed = settings.model_copy(update={"ai_model": "claude-9"})
    assert "preço" in (create_app(changed, provider).state.agents.status().problem or "")


def test_viewers_cannot_run_or_read_agent_work(
    client: TestClient, provider: ScriptedProvider, db: Session
) -> None:
    provider.replies = [answer()]
    run_id = run(client)["id"]
    user = db.scalars(select(User)).one()
    user.roles = [db.scalars(select(Role).where(Role.code == VIEWER)).one()]
    db.commit()
    assert client.post("/api/v1/agents/EXEC-001/runs", json=TASK).status_code == 403
    assert (
        client.put("/api/v1/agents/EXEC-001/status", json={"status": "paused"}).status_code == 403
    )
    for path in ("agent-runs", f"agent-runs/{run_id}", "analytics/usage"):
        assert client.get(f"/api/v1/{path}").status_code == 403


def test_runs_of_other_organizations_are_invisible(
    client: TestClient, provider: ScriptedProvider, db: Session
) -> None:
    from backend.identity.models import Organization

    provider.replies = [answer()]
    run_id = run(client)["id"]
    other = Organization(name="Outra")
    db.add(other)
    db.flush()
    db.execute(update(AgentRun).values(organization_id=other.id))
    db.execute(update(LlmUsage).values(organization_id=other.id))
    db.commit()
    assert client.get(f"/api/v1/agent-runs/{run_id}").status_code == 404
    assert client.get("/api/v1/agent-runs").json() == []
    assert client.get("/api/v1/analytics/usage").json()["by_agent"] == []


def test_usage_adds_up(client: TestClient, provider: ScriptedProvider) -> None:
    provider.replies = [answer()]
    run(client)
    usage = client.get("/api/v1/analytics/usage").json()
    assert usage["by_agent"][0]["code"] == "EXEC-001"
    assert Decimal(usage["spent_24h_usd"]) == Decimal("0.007")
    assert Decimal(usage["by_day"][0]["estimated_cost_usd"]) == Decimal("0.007")


def test_new_permissions_reach_existing_owners_only(client: TestClient, db: Session) -> None:
    roles = {role.code: role for role in db.scalars(select(Role))}
    new = {"agents.run", "agents.manage", "usage.read"}
    assert new <= {item.code for item in roles["owner"].permissions}
    assert not new & {item.code for item in roles[VIEWER].permissions}
    assert new <= set(db.scalars(select(Permission.code)))
    assert db.scalars(select(Agent).where(Agent.status != "planned")).all() == []
    assert db.scalars(select(AgentRunStep)).all() == []
