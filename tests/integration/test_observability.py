import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import httpx2
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from backend.agents.models import AgentRun
from backend.core.config import Settings
from backend.observability.export import TraceExporter
from tests.integration.test_agent_runs import activate, client, finish, provider, run, start
from tests.scripted_provider import ScriptedProvider, action, answer, calls, fact

__all__ = ["client", "provider"]

SECRET = "sk-lf-segredo-de-teste"


def performance(client: TestClient) -> Any:
    return client.get("/api/v1/analytics/performance").json()


def test_no_data_means_no_number(client: TestClient) -> None:
    result = performance(client)
    assert result["by_agent"] == []
    overview = result["overview"]
    assert all(value["total"] == 0 for value in overview.values() if isinstance(value, dict))
    assert overview["median_task_seconds"] is None and overview["average_mission_cost"] is None


def test_metrics_count_what_happened(client: TestClient, provider: ScriptedProvider) -> None:
    provider.replies = [
        calls(("calculator", {"expression": "1 + 1"}), ("calculator", {"expression": "1 / 0"})),
        answer(findings=[fact("São dois.", "R1"), {**fact("Talvez três."), "kind": "hypothesis"}]),
    ]
    run(client)
    overview = performance(client)["overview"]
    assert overview["task_completion"] == {"part": 1, "total": 1}
    assert overview["tool_success"] == {"part": 1, "total": 2}
    assert overview["evidence_coverage"] == {"part": 1, "total": 2}
    [row] = performance(client)["by_agent"]
    assert (row["code"], Decimal(row["cost"])) == ("EXEC-001", Decimal("0.014"))
    alone = client.get("/api/v1/analytics/performance/EXEC-001").json()
    assert alone == row
    assert client.get("/api/v1/analytics/performance/EXEC-002").json()["tasks"] == 0
    usage = client.get("/api/v1/analytics/usage").json()
    assert usage["by_stage"][0]["stage"] == "Tarefa"
    assert (usage["by_stage"][0]["runs"], usage["by_stage"][0]["calls"]) == (1, 2)


def test_trace_nests_delegated_work(client: TestClient, provider: ScriptedProvider) -> None:
    provider.replies = [
        calls(("delegate_task", {"agent_code": "EXEC-003", "objective": "Veja os custos."})),
        calls(("ai_costs", {"days": 7})),
        answer(),
        answer(),
    ]
    activate(client, "EXEC-001", "EXEC-003")
    parent = finish(client, start(client))
    child_id = parent["steps"][0]["child_run_id"]
    trace = client.get(f"/api/v1/agent-runs/{child_id}/trace").json()
    spans = {span["id"]: span for span in trace["spans"]}
    assert trace["id"] == parent["id"]
    delegation = spans[spans[child_id]["parent_id"]]
    assert (delegation["kind"], delegation["name"]) == ("tool", "Delegar tarefa")
    assert delegation["parent_id"] == parent["id"]
    kinds = [span["kind"] for span in trace["spans"]]
    assert (kinds.count("model"), kinds.count("tool"), kinds.count("agent")) == (4, 2, 2)
    assert all(span["started_at"] <= span["ended_at"] for span in trace["spans"])


def test_blocked_action_has_no_negative_duration(
    client: TestClient, provider: ScriptedProvider
) -> None:
    provider.replies = [answer(proposed_actions=[action("payment")])]
    done = run(client)
    spans = client.get(f"/api/v1/agent-runs/{done['id']}/trace").json()["spans"]
    [blocked] = [span for span in spans if span["kind"] == "approval"]
    assert blocked["status"] == "blocked"
    assert blocked["ended_at"] >= blocked["started_at"]


def test_export_sends_metadata_once(
    client: TestClient, provider: ScriptedProvider, db: Session, settings: Settings
) -> None:
    provider.replies = [calls(("calculator", {"expression": "6 * 7"})), answer("Texto reservado.")]
    done = run(client)
    sent: list[httpx2.Request] = []
    status = 500

    def respond(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return httpx2.Response(status)

    transport = httpx2.MockTransport(respond)
    assert TraceExporter(settings, transport).export(db) == 0
    assert sent == []
    chosen = Settings(
        _env_file=None,
        **{
            **settings.model_dump(),
            "langfuse_project_id": "projeto",
            "langfuse_secret_key": SECRET,
        },
    )
    exporter = TraceExporter(chosen, transport)
    assert exporter.export(db) == 0
    status = 200
    assert exporter.export(db) == 1
    assert exporter.export(db) == 0
    assert len(sent) == 2
    request = sent[1]
    assert request.headers["authorization"] == f"Bearer {SECRET}"
    body = request.content.decode()
    for private in ("Texto reservado", "6 * 7", "Avalie a situação", SECRET):
        assert private not in body
    spans = json.loads(body)["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert {span["traceId"] for span in spans} == {UUID(done["id"]).hex}
    assert all(len(span["spanId"]) == 16 for span in spans)
    ids = {span["spanId"] for span in spans}
    assert all(span["parentSpanId"] in ids for span in spans if span["parentSpanId"])

    old = datetime.now(UTC) - timedelta(days=2)
    db.execute(update(AgentRun).values(trace_exported_at=None, finished_at=old))
    db.commit()
    assert exporter.export(db) == 0


def test_audit_can_be_filtered(client: TestClient, provider: ScriptedProvider) -> None:
    provider.replies = [answer()]
    run(client)

    def events(**filters: Any) -> list[Any]:
        response = client.get("/api/v1/audit-logs", params=filters)
        assert response.status_code == 200, response.text
        return list(response.json()["items"])

    by_agent = events(actor_type="agent")
    assert {item["actor_name"] for item in by_agent} == {"CEO Agent"}
    assert {item["entity_type"] for item in events(entity_type="agent")} == {"agent"}
    assert events(since="2100-01-01T00:00:00Z") == []
    assert len(events(until="2100-01-01T00:00:00Z")) == len(events())
    assert client.get("/api/v1/audit-logs", params={"actor_type": "x"}).status_code == 422
    missing = client.get("/api/v1/audit-logs", params={"mission_id": str(UUID(int=1))})
    assert missing.status_code == 404
