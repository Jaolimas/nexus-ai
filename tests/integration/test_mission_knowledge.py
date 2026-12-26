"""Memórias, documentos, sigilo e rastro dentro de uma missão."""

import json
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.ai.ports import ModelRequest, ModelResponse
from tests.integration.test_knowledge import add, become_viewer, remember
from tests.integration.test_missions import Team, approved, client, team
from tests.scripted_provider import answer, calls, fact

__all__ = ["client", "team"]

SECRET = "O orçamento de marketing é de dez mil reais."


def reads_budget(data: dict[str, Any], request: ModelRequest) -> ModelResponse:
    """Só a tarefa do CFO consulta o documento."""
    if data["tarefa"]["key"] == "T1" and len(request.messages) == 1:
        return calls(("search_documents", {"query": "orçamento marketing"}))
    if data["tarefa"]["key"] == "T1":
        return answer("Conferi.", findings=[fact("Há orçamento.", "R1")])
    return answer("Entrega.")


def test_mission_keeps_a_confidential_document_inside_its_reach(
    client: TestClient, team: Team, db: Session
) -> None:
    add(client, SECRET, classification="confidential", departments=["FIN"])
    note = "Relatórios em até uma página."
    remember(client, content=note, kind="preference")
    team.handlers["task"] = reads_budget
    mission = approved(client)
    assert mission["status"] == "completed", mission
    assert mission["confidential"] is True

    [read] = [task for task in mission["tasks"] if task["agent"]["code"] == "EXEC-003"][:1]
    run = client.get(f"/api/v1/agent-runs/{read['deliveries'][0]['run_id']}").json()
    assert SECRET in json.dumps(run["steps"][0]["result"], ensure_ascii=False)

    # O revisor sabe que houve uma consulta, sem receber o texto que não pode ler.
    reviews = [data for stage, data, _ in team.requests if stage == "review"]
    [seen] = [data for data in reviews if data["tarefa"]["key"] == "T1"]
    assert SECRET not in json.dumps(seen, ensure_ascii=False)
    assert "fora do seu alcance" in seen["consultas_feitas"][0]["resposta"]
    assert seen["consultas_feitas"][-1] == {"ref": "M1", "memoria": note}

    # A memória chega a quem produz e não a quem avalia.
    texts = {stage: request.messages[0].text for stage, _, request in team.requests}  # type: ignore[union-attr]
    assert all(f"M1: {note}" in texts[stage] or note in texts[stage] for stage in ("plan", "task"))
    assert "plan_review" in texts and note not in texts["plan_review"]

    trace = client.get(f"/api/v1/missions/{mission['id']}/trace").json()
    kinds = [span["kind"] for span in trace["spans"]]
    # 9 etapas de agentes e 10 chamadas: a tarefa do CFO precisou de duas.
    assert (kinds.count("mission"), kinds.count("agent")) == (1, 9)
    assert (kinds.count("model"), kinds.count("tool")) == (10, 1)
    ids = {span["id"] for span in trace["spans"]}
    assert all(span["parent_id"] in ids for span in trace["spans"][1:])
    audit = client.get(f"/api/v1/audit-logs?mission_id={mission['id']}").json()["items"]
    assert {"mission.created", "mission.finished"} <= {item["event_type"] for item in audit}
    assert not {"document.added", "auth.login"} & {item["event_type"] for item in audit}

    become_viewer(db, "missions.read", "agents.run", "knowledge.read", "audit.read")
    for path in ("", "/trace"):
        assert client.get(f"/api/v1/missions/{mission['id']}{path}").status_code == 403
