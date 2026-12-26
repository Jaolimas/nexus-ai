import json
import threading
import time
from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from apps.api.app import create_app
from backend.agents.models import AgentRun
from backend.ai.ports import (
    ModelError,
    ModelRequest,
    ModelResponse,
    ModelTurn,
    ToolResult,
    UserMessage,
)
from backend.audit.models import AuditLog
from backend.core.config import Settings
from backend.missions.models import Mission
from tests.conftest import ORIGIN, Account
from tests.scripted_provider import USAGE, answer, calls, fact

OBJECTIVE = {"objective": "Decida se a empresa deve abrir um blog neste mês."}
Handler = Callable[[dict[str, Any], ModelRequest], ModelResponse]


def reply(body: dict[str, Any]) -> ModelResponse:
    return ModelResponse(ModelTurn([{"type": "message"}]), USAGE, text=json.dumps(body))


def task(key: str, agent: str, *depends_on: str, required: bool = True) -> dict[str, Any]:
    return {
        "key": key,
        "title": f"Tarefa {key}",
        "objective": f"Analise a parte {key} do problema.",
        "agent_code": agent,
        "depends_on": list(depends_on),
        "acceptance_criteria": ["Responde ao pedido", "Cita as fontes"],
        "required": required,
    }


TASKS = [task("T1", "EXEC-003"), task("T2", "EXEC-004"), task("T3", "EXEC-002", "T1", "T2")]


def plan(tasks: list[dict[str, Any]] = TASKS, **changes: Any) -> ModelResponse:
    body = {
        "status": "completed",
        "title": "Blog da empresa",
        "summary": "Analisar custo e esforço, depois decidir.",
        "tasks": tasks,
        "limitations": [],
    }
    return reply(body | changes)


def verdict(approved: bool = True) -> ModelResponse:
    return reply({"approved": approved, "summary": "Ok.", "changes": [] if approved else ["T9"]})


def review(*met: bool) -> ModelResponse:
    checks = [{"number": n, "met": ok, "note": "visto"} for n, ok in enumerate(met, start=1)]
    fixes = [] if all(met) else ["Cite as fontes."]
    return reply({"summary": "Revisado.", "criteria": checks, "corrections": fixes})


class Team:
    """Provedor de teste que responde conforme a etapa da missão, em qualquer ordem."""

    name = "scripted"

    def __init__(self) -> None:
        self.requests: list[tuple[str, dict[str, Any], ModelRequest]] = []
        self.count: dict[str, int] = defaultdict(int)
        self.handlers: dict[str, Handler] = {
            "plan": lambda *_: plan(),
            "plan_review": lambda *_: verdict(),
            "task": lambda data, _: answer(f"Entrega {data['tarefa']['key']}"),
            "review": lambda *_: review(True, True),
            "report": lambda *_: answer("Abra o blog.", findings=[fact("Cabe no caixa.", "T1")]),
        }
        self._lock = threading.Lock()

    def generate(self, request: ModelRequest) -> ModelResponse:
        first = request.messages[0]
        assert isinstance(first, UserMessage)
        # Depois dos dados podem vir as memórias entregues ao agente.
        data, _ = json.JSONDecoder().raw_decode(first.text.split("\nDados:\n", 1)[1])
        if "equipe" in data:
            stage = "plan"
        elif "plano" in data:
            stage = "plan_review"
        elif "entrega" in data:
            stage = "review"
        elif "tarefas" in data:
            stage = "report"
        else:
            stage = "task"
        # Copia a lista: o runtime continua acrescentando mensagens a ela.
        request = replace(request, messages=list(request.messages))
        with self._lock:
            self.requests.append((stage, data, request))
            self.count[stage] += 1
        return self.handlers[stage](data, request)

    def once(self, stage: str, special: Handler) -> None:
        """Responde de forma especial só na primeira vez em que a etapa acontece."""
        usual, used = self.handlers[stage], threading.Event()

        def handler(data: dict[str, Any], request: ModelRequest) -> ModelResponse:
            if used.is_set():
                return usual(data, request)
            used.set()
            return special(data, request)

        self.handlers[stage] = handler


def fail(code: str, *, retryable: bool = False) -> Handler:
    def handler(*_: Any) -> ModelResponse:
        raise ModelError(code, f"Falha {code}.", retryable=retryable)

    return handler


@pytest.fixture
def team() -> Team:
    return Team()


def connect(settings: Settings, team: Team, owner: Account) -> TestClient:
    app = create_app(settings, team)
    app.state.agents._runtime._retry_seconds = 0
    client = TestClient(app, headers={"Origin": ORIGIN})
    credentials = {"email": owner.email, "password": owner.password}
    assert client.post("/api/v1/auth/login", json=credentials).status_code == 200
    return client


@pytest.fixture
def client(settings: Settings, team: Team, owner: Account) -> Iterator[TestClient]:
    with connect(settings, team, owner) as test_client:
        for number in range(1, 5):
            path = f"/api/v1/agents/EXEC-00{number}/status"
            assert test_client.put(path, json={"status": "active"}).status_code == 200
        yield test_client


def create(client: TestClient, **changes: Any) -> str:
    response = client.post("/api/v1/missions", json=OBJECTIVE | changes)
    assert response.status_code == 202, response.text
    return str(response.json()["id"])


def wait(client: TestClient, mission_id: str) -> dict[str, Any]:
    for _ in range(400):
        mission: dict[str, Any] = client.get(f"/api/v1/missions/{mission_id}").json()
        if mission["status"] not in ("planning", "running"):
            return mission
        time.sleep(0.03)
    raise AssertionError("a missão não parou")


def decide(client: TestClient, mission: dict[str, Any], action: str, comment: str = "") -> Any:
    body = {"action": action, "plan_version": mission["plan_version"], "comment": comment}
    return client.post(f"/api/v1/missions/{mission['id']}/plan-decision", json=body)


def approved(client: TestClient, **changes: Any) -> dict[str, Any]:
    mission = wait(client, create(client, **changes))
    assert mission["status"] == "awaiting_approval", mission
    assert decide(client, mission, "approve").status_code == 202
    return wait(client, mission["id"])


def states(mission: dict[str, Any]) -> list[str]:
    return [item["status"] for item in mission["tasks"]]


def test_mission_goes_from_plan_to_report_through_several_agents(
    client: TestClient, team: Team, db: Session
) -> None:
    mission = wait(client, create(client))
    assert mission["status"] == "awaiting_approval"
    assert mission["title"] == "Blog da empresa"
    assert mission["plan_review"]["approved"] is True
    # Nada é executado antes da aprovação do plano.
    assert states(mission) == ["pending"] * 3 and team.count["task"] == 0

    assert decide(client, mission, "approve").status_code == 202
    mission = wait(client, mission["id"])
    assert mission["status"] == "completed", mission
    assert states(mission) == ["completed"] * 3
    assert mission["report"]["summary"] == "Abra o blog."
    assert mission["tasks"][2]["depends_on"] == ["T1", "T2"]
    # 1 plano, 1 validação, 3 tarefas, 3 revisões e 1 relatório.
    assert Decimal(mission["estimated_cost_usd"]) == 9 * Decimal("0.007")

    # A tarefa dependente recebe as entregas anteriores.
    last = next(
        data
        for stage, data, _ in team.requests
        if stage == "task" and len(data["resultados_anteriores"]) == 2
    )
    assert last["resultados_anteriores"][0]["entrega"]["summary"] == "Entrega T1"
    # Ninguém revisa a própria entrega, e quem executa não pode delegar por fora do plano.
    for item in mission["tasks"]:
        assert item["deliveries"][0]["review"]["reviewer"]["code"] != item["agent"]["code"]
    for stage, _, request in team.requests:
        assert "delegate_task" not in {tool.name for tool in request.tools}
        assert stage == "task" or not request.tools
    runs = db.scalars(select(AgentRun)).all()
    assert len({run.correlation_id for run in runs}) == 1
    events = set(db.scalars(select(AuditLog.event_type)))
    assert {"mission.created", "mission.plan_approve", "mission.finished"} <= events
    # As etapas internas não poluem a lista de tarefas avulsas.
    assert client.get("/api/v1/agent-runs").json() == []
    # Os checkpoints somem depois do fim.
    assert db.scalar(text("SELECT count(*) FROM langgraph.checkpoints")) == 0


def test_independent_tasks_run_at_the_same_time(client: TestClient, team: Team) -> None:
    together = threading.Barrier(2, timeout=5)

    def work(data: dict[str, Any], _: ModelRequest) -> ModelResponse:
        if data["tarefa"]["key"] in ("T1", "T2"):
            together.wait()
        return answer()

    team.handlers["task"] = work
    assert approved(client)["status"] == "completed"


def test_reviewer_asks_for_one_correction(client: TestClient, team: Team) -> None:
    team.once("review", lambda *_: review(True, False))
    mission = approved(client)
    assert mission["status"] == "completed"
    corrected = [item for item in mission["tasks"] if len(item["deliveries"]) == 2]
    assert len(corrected) == 1
    assert [d["review"]["approved"] for d in corrected[0]["deliveries"]] == [False, True]
    data = next(d for stage, d, _ in team.requests if stage == "task" and "correcoes_pedidas" in d)
    assert data["correcoes_pedidas"] == ["Cite as fontes."]


@pytest.mark.parametrize(("required", "expected"), [(True, "failed"), (False, "partial")])
def test_unaccepted_work_is_never_reported_as_done(
    client: TestClient, team: Team, required: bool, expected: str
) -> None:
    tasks = [
        task("T1", "EXEC-003", required=required),
        task("T2", "EXEC-004"),
        task("T3", "EXEC-002", "T1", required=required),
    ]
    team.handlers["plan"] = lambda *_: plan(tasks)
    team.handlers["review"] = lambda data, _: review(True, data["tarefa"]["key"] != "T1")
    team.handlers["report"] = lambda *_: answer("Parcial.", findings=[fact("Visto.", "T2")])
    mission = approved(client)
    assert mission["status"] == expected
    assert states(mission) == ["failed", "completed", "skipped"]
    assert mission["message"] == "Não concluídas: T1, T3."
    assert "Critérios: 2" in mission["tasks"][0]["error_message"]
    assert len(mission["tasks"][0]["deliveries"]) == 2
    assert mission["report"]["summary"] == "Parcial."


def test_report_cannot_cite_work_that_was_not_accepted(client: TestClient, team: Team) -> None:
    team.handlers["report"] = lambda *_: answer(findings=[fact("Inventado.", "T7")])
    mission = approved(client)
    assert (mission["status"], mission["report"]) == ("failed", None)
    assert "relatório falhou" in mission["message"]


@pytest.mark.parametrize(
    ("tasks", "explanation"),
    [
        ([task("T1", "EXEC-003")], "de 3 a 6 tarefas"),
        ([task("T1", "MKT-001"), *TASKS[1:]], "não pode receber tarefas"),
        ([task("T1", "EXEC-001"), *TASKS[1:]], "não pode receber tarefas"),
        ([task("T1", "EXEC-003", "T2"), *TASKS[1:]], "tarefas anteriores"),
        ([TASKS[0], TASKS[0], TASKS[2]], "key T2"),
    ],
)
def test_invalid_plans_go_back_to_the_planner(
    client: TestClient, team: Team, tasks: list[dict[str, Any]], explanation: str
) -> None:
    team.once("plan", lambda *_: plan(tasks))
    mission = wait(client, create(client))
    assert (mission["status"], mission["plan_version"]) == ("awaiting_approval", 1)
    retry = team.requests[1][2].messages[-1]
    assert isinstance(retry, UserMessage) and explanation in retry.text


def test_only_active_agents_enter_the_plan(client: TestClient, team: Team) -> None:
    client.put("/api/v1/agents/EXEC-003/status", json={"status": "paused"})
    team.handlers["plan"] = lambda *_: plan(
        [task("T1", "EXEC-002"), task("T2", "EXEC-004"), task("T3", "EXEC-002")]
    )
    assert wait(client, create(client))["status"] == "awaiting_approval"
    assert [item["code"] for item in team.requests[0][1]["equipe"]] == ["EXEC-002", "EXEC-004"]


def test_validator_gets_one_correction_then_the_person_decides(
    client: TestClient, team: Team
) -> None:
    team.handlers["plan_review"] = lambda *_: verdict(False)
    mission = wait(client, create(client))
    assert (mission["status"], mission["plan_version"]) == ("awaiting_approval", 2)
    assert mission["plan_review"]["approved"] is False
    assert team.requests[2][1]["mudancas_pedidas"] == "T9"


def test_person_can_change_or_reject_the_plan(client: TestClient, team: Team, db: Session) -> None:
    first = wait(client, create(client))
    assert decide(client, first, "change").status_code == 422
    assert decide(client, first, "change", "Inclua o custo.").status_code == 202
    second = wait(client, first["id"])
    assert (second["status"], second["plan_version"]) == ("awaiting_approval", 2)
    assert team.requests[-2][1]["mudancas_pedidas"] == "Inclua o custo."
    # Aprovar uma versão que já foi substituída não vale.
    assert decide(client, first, "approve").status_code == 409
    assert decide(client, second, "reject").status_code == 202
    final = wait(client, first["id"])
    assert (final["status"], final["message"]) == ("cancelled", "O plano foi recusado.")
    assert states(final) == ["cancelled"] * 3 and team.count["task"] == 0
    assert decide(client, second, "approve").status_code == 409
    assert db.scalar(text("SELECT count(*) FROM langgraph.checkpoints")) == 0


def test_provider_outage_pauses_and_resume_does_not_repeat_finished_work(
    client: TestClient, team: Team
) -> None:
    broken = threading.Event()
    broken.set()

    def work(data: dict[str, Any], request: ModelRequest) -> ModelResponse:
        if data["tarefa"]["key"] == "T3" and broken.is_set():
            return fail("provider_quota")(data, request)
        return answer()

    team.handlers["task"] = work
    mission = approved(client)
    assert (mission["status"], mission["message"]) == ("interrupted", "Falha provider_quota.")
    assert states(mission)[:2] == ["completed", "completed"]
    broken.clear()
    assert client.post(f"/api/v1/missions/{mission['id']}/resume", json={}).status_code == 202
    mission = wait(client, mission["id"])
    assert mission["status"] == "completed", mission
    assert (team.count["plan"], team.count["task"], team.count["review"]) == (1, 4, 3)


def test_temporary_failures_are_retried(client: TestClient, team: Team) -> None:
    team.once("task", fail("provider_timeout", retryable=True))
    # Duas respostas inválidas seguidas encerram uma execução; a missão tenta mais uma vez.
    team.once("report", lambda *_: reply({}))
    team.once("report", lambda *_: reply({}))
    assert approved(client)["status"] == "completed"


def test_failed_planning_pauses_with_the_reason(client: TestClient, team: Team) -> None:
    team.handlers["plan"] = lambda *_: reply({})
    mission = wait(client, create(client))
    assert mission["status"] == "interrupted"
    assert mission["message"] == "O agente não entregou um resultado válido."


def test_answer_that_does_not_fit_is_not_paid_twice(client: TestClient, team: Team) -> None:
    team.handlers["task"] = lambda *_: ModelResponse(ModelTurn([]), USAGE, truncated=True)
    mission = approved(client)
    assert (mission["status"], states(mission)) == ("failed", ["failed", "failed", "skipped"])
    assert team.count["task"] == 2


def test_mission_budget_pauses_and_can_be_raised(client: TestClient, team: Team) -> None:
    expensive = replace(USAGE, output_tokens=22_000)
    team.handlers["task"] = lambda *_: answer(usage=expensive)
    mission = approved(client, budget_usd="0.50")
    assert mission["status"] == "interrupted", mission
    assert mission["message"] == "O limite de gasto da missão acabou."
    assert states(mission)[2] != "completed"
    path = f"/api/v1/missions/{mission['id']}/resume"
    assert client.post(path, json={"budget_usd": "1.00"}).status_code == 202
    mission = wait(client, mission["id"])
    assert mission["status"] == "completed" and Decimal(mission["budget_usd"]) == 1


def test_cancel_stops_running_agents(client: TestClient, team: Team) -> None:
    working, release = threading.Event(), threading.Event()

    def work(*_: Any) -> ModelResponse:
        working.set()
        release.wait(5)
        return calls(("organization_overview", {}))

    team.handlers["task"] = work
    mission = wait(client, create(client))
    decide(client, mission, "approve")
    assert working.wait(5)
    # Só uma missão por vez, e as etapas não são canceladas isoladamente.
    assert client.post("/api/v1/missions", json=OBJECTIVE).status_code == 409
    run_id = client.get(f"/api/v1/missions/{mission['id']}").json()["tasks"][0]["deliveries"][0][
        "run_id"
    ]
    assert client.post(f"/api/v1/agent-runs/{run_id}/cancel").status_code == 409
    assert client.post(f"/api/v1/missions/{mission['id']}/cancel").status_code == 202
    release.set()
    mission = wait(client, mission["id"])
    assert mission["status"] == "cancelled" and "completed" not in states(mission)
    assert team.count["review"] == 0
    assert client.post(f"/api/v1/missions/{mission['id']}/cancel").status_code == 409


def test_mission_survives_a_restart_of_the_api(
    settings: Settings, team: Team, owner: Account, client: TestClient
) -> None:
    working, release = threading.Event(), threading.Event()

    def stuck(*_: Any) -> ModelResponse:
        working.set()
        release.wait(5)
        return answer("Resposta que chegou tarde.")

    team.once("task", stuck)
    waiting = wait(client, create(client))
    decide(client, waiting, "approve")
    assert working.wait(5)
    client.app.state.missions.shutdown()  # type: ignore[attr-defined]

    with connect(settings, team, owner) as restarted:
        mission = wait(restarted, waiting["id"])
        assert mission["status"] == "interrupted" and "retomar" in mission["message"]
        assert (
            restarted.post(f"/api/v1/missions/{mission['id']}/resume", json={}).status_code == 202
        )
        release.set()  # O processo antigo termina, mas não é mais dono da missão.
        mission = wait(restarted, mission["id"])
        assert mission["status"] == "completed", mission
        assert team.count["plan"] == 1


def test_mission_of_a_dead_process_becomes_resumable(
    client: TestClient, db: Session, team: Team
) -> None:
    mission = wait(client, create(client))
    old = datetime.now(UTC) - timedelta(minutes=5)
    db.execute(update(Mission).values(status="running", heartbeat_at=old))
    db.commit()
    mission = wait(client, mission["id"])
    assert mission["status"] == "interrupted"
    # A decisão se perdeu com o processo: ao retomar, a pergunta volta.
    client.post(f"/api/v1/missions/{mission['id']}/resume", json={})
    mission = wait(client, mission["id"])
    assert mission["status"] == "awaiting_approval"
    assert team.count["plan"] == 1
    decide(client, mission, "approve")
    assert wait(client, mission["id"])["status"] == "completed"


def test_external_content_stays_out_of_the_instructions(client: TestClient, team: Team) -> None:
    team.once("task", lambda *_: calls(("organization_overview", {})))
    assert approved(client)["status"] == "completed"
    evidence = [data["consultas_feitas"] for stage, data, _ in team.requests if stage == "review"]
    assert [item[0]["consulta"] for item in evidence if item] == ["organization_overview"]
    for _, _, request in team.requests:
        assert OBJECTIVE["objective"] not in request.instructions
        assert not any(
            isinstance(m, ToolResult) and "ref" not in m.output for m in request.messages
        )


def test_events_stream_follows_the_mission_and_resumes(client: TestClient) -> None:
    mission = approved(client)
    path = f"/api/v1/missions/{mission['id']}/events"
    with client.stream("GET", path) as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        body = "".join(response.iter_text())
    sent = [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]
    assert sent == mission["events"]
    assert (sent[0]["kind"], sent[-1]["kind"]) == ("created", "completed")
    middle = {"Last-Event-ID": str(sent[-2]["id"])}
    with client.stream("GET", path, headers=middle) as response:
        assert "".join(response.iter_text()).count("data: ") == 1
    assert client.get(path, headers={"Last-Event-ID": str(sent[-1]["id"])}).status_code == 204


def test_missions_require_active_leaders_login_and_ownership(
    client: TestClient, db: Session
) -> None:
    client.put("/api/v1/agents/EXEC-002/status", json={"status": "paused"})
    listed = client.get("/api/v1/missions").json()
    assert "Falta ativar: COO" in listed["problem"] and listed["items"] == []
    assert client.post("/api/v1/missions", json=OBJECTIVE).status_code == 409
    client.put("/api/v1/agents/EXEC-002/status", json={"status": "active"})
    assert client.post("/api/v1/missions", json={"objective": "curto"}).status_code == 422
    missing = "/api/v1/missions/00000000-0000-0000-0000-000000000000"
    for path in (missing, f"{missing}/events"):
        assert client.get(path).status_code == 404
    db.execute(text("DELETE FROM role_permissions WHERE permission_code = 'agents.run'"))
    db.commit()
    assert client.get("/api/v1/missions").status_code == 403
    client.cookies.clear()
    assert client.get("/api/v1/missions").status_code == 401
    assert client.get(f"{missing}/events").status_code == 401
