"""Preenche um banco vazio com a empresa de demonstração.

As respostas dos agentes foram geradas pelo Claude em avaliações reais; os pedidos, as pessoas, os
documentos e os valores são fictícios. Nada aqui chama a IA.
"""

import json
import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.agents.models import AgentRun, AgentRunStep, LlmUsage
from backend.approvals.models import ApprovalRequest
from backend.approvals.policy import payload_hash
from backend.audit.models import AuditLog
from backend.audit.service import record_audit
from backend.core.config import Settings
from backend.core.errors import AppError
from backend.identity.models import Organization, User
from backend.identity.service import IdentityService
from backend.knowledge.embeddings import LocalEmbedder
from backend.knowledge.models import AgentMemory
from backend.knowledge.service import KnowledgeService
from backend.missions.models import Mission, MissionEvent, MissionTask
from backend.organization.models import Agent

DATA = Path(__file__).with_name("data.json")
MODEL = "claude-opus-5-6"
# Uma visita precisa encontrar o que aprovar mesmo semanas depois da carga.
_APPROVAL_DAYS = 30
# O último registro da carga: sem ele, ela não terminou.
_DONE = "demo.seeded"


def seed_demo(sessions: sessionmaker[Session], settings: Settings) -> bool:
    """Devolve False se a demonstração já existe. Nunca grava em um banco com dados reais."""
    if not settings.demo_mode:
        raise AppError("Ligue DEMO_MODE=true e use um banco só para a demonstração.")
    data = json.loads(DATA.read_text(encoding="utf-8"))
    with sessions() as db:
        flags = db.scalars(select(Organization.is_demo)).all()
        if flags:
            if all(flags):
                if db.scalar(select(AuditLog.id).where(AuditLog.event_type == _DONE)) is None:
                    raise AppError(
                        "A carga anterior parou no meio. Recrie o banco e tente de novo."
                    )
                return False
            raise AppError("Este banco tem uma organização real. Use outro para a demonstração.")
        user = IdentityService(db, settings).create_owner(
            organization_name="Empresa fictícia",
            email="visita@demo.example",
            display_name="Visita da demonstração",
            # Ninguém conhece esta senha: a entrada é pelo botão da demonstração.
            password=secrets.token_urlsafe(32),
            demo=True,
        )
        _Seed(db, sessions, settings, user, data).run()
    return True


class _Seed:
    def __init__(
        self,
        db: Session,
        sessions: sessionmaker[Session],
        settings: Settings,
        user: User,
        data: dict[str, Any],
    ) -> None:
        self._db = db
        self._user = user
        self._data = data
        self._knowledge = KnowledgeService(
            sessions, LocalEmbedder(settings.embedding_model_path), indexes=False
        )
        self._agents = {
            agent.employee_code: agent
            for agent in db.scalars(
                select(Agent).where(Agent.organization_id == user.organization_id)
            )
        }
        self._documents: dict[str, str] = {}
        self._memories: dict[str, UUID] = {}
        newest = max(self._time(run["created_at"]) for run in self._all_runs())
        # Dias inteiros, para o horário e a duração continuarem os medidos.
        self._shift = timedelta(days=max((datetime.now(UTC) - newest).days, 0))
        self._back = timedelta()

    def run(self) -> None:
        self._add_documents()
        self._add_memories(first=True)
        # As avaliações rodaram todas no mesmo dia. Espalhadas, o histórico fica legível.
        singles = []
        for days, run in enumerate(self._data["runs"]):
            self._back = timedelta(days=days)
            singles.append(self._add_run(run))
        self._add_memories(first=False, runs=singles)
        for weeks, mission in enumerate(reversed(self._data["missions"])):
            self._back = timedelta(weeks=weeks)
            self._add_mission(mission)
        record_audit(
            self._db,
            organization_id=self._user.organization_id,
            actor_type="system",
            event_type=_DONE,
            entity_type="organization",
            entity_id=self._user.organization_id,
            details={"origin": self._data["origin"]},
        )
        self._db.commit()

    def _all_runs(self) -> list[dict[str, Any]]:
        inside = [run for mission in self._data["missions"] for run in mission["runs"]]
        return [*self._data["runs"], *inside]

    @staticmethod
    def _time(value: str) -> datetime:
        return datetime.fromisoformat(value)

    def _moved(self, value: str | None, *, keep: bool = False) -> datetime | None:
        if value is None:
            return None
        return self._time(value) if keep else self._time(value) + self._shift - self._back

    def _with_documents(self, value: Any) -> Any:
        """Troca as referências pelos documentos criados neste banco."""
        content = json.dumps(value)
        for reference, document_id in self._documents.items():
            content = content.replace(f"doc:{reference}", document_id)
        return json.loads(content)

    def _add_documents(self) -> None:
        for item in self._data["documents"]:
            document = self._knowledge.add_document(
                self._db,
                self._user,
                file_name=item["file_name"],
                data=item["text"].encode(),
                title=item["title"],
                source="Documento fictício",
                classification=item["classification"],
                departments=item["departments"],
                expires_at=None,
            )
            self._documents[item["ref"]] = str(document.id)

    def _add_memories(self, *, first: bool, runs: list[AgentRun] | None = None) -> None:
        """As memórias em uso vêm antes das tarefas; as sugeridas, depois da tarefa de origem."""
        for item in self._data["memories"]:
            active = item["status"] == "active"
            if active != first:
                continue
            run = runs[item["from_run"]] if runs else None
            agent = self._agents[item["agent"]] if item["agent"] else None
            memory = AgentMemory(
                id=uuid4(),
                organization_id=self._user.organization_id,
                scope=item["scope"],
                agent_id=agent.id if agent else None,
                kind=item["kind"],
                status=item["status"],
                content=item["content"],
                reason=item["reason"],
                proposed_by=run.agent_id if run else None,
                run_id=run.id if run else None,
                decided_by=self._user.id if active else None,
                decided_at=datetime.now(UTC) if active else None,
            )
            self._db.add(memory)
            self._db.flush()
            self._memories[item["ref"]] = memory.id

    def _add_mission(self, item: dict[str, Any]) -> None:
        workflow = item["workflow"] or {}
        plan = {
            "status": "completed",
            "title": item["title"],
            "summary": item["plan_summary"],
            "limitations": item["plan_limitations"],
            "tasks": [
                {
                    "key": task["key"],
                    "title": task["title"],
                    "objective": task["description"],
                    "agent_code": task["agent"],
                    "depends_on": task["depends_on"],
                    "acceptance_criteria": task["acceptance_criteria"],
                    "required": task["required"],
                }
                for task in item["tasks"]
            ],
        }
        mission = Mission(
            id=uuid4(),
            organization_id=self._user.organization_id,
            created_by=self._user.id,
            title=item["title"],
            objective=item["objective"],
            status=item["status"],
            budget_usd=Decimal(item["budget_usd"]),
            workflow_code=workflow.get("code"),
            workflow_version=workflow.get("version"),
            plan_version=1,
            plan=plan,
            plan_review=item["plan_review"],
            message=item["message"],
            created_at=self._moved(item["created_at"]),
            finished_at=self._moved(item["finished_at"]),
        )
        self._db.add(mission)
        self._db.flush()
        tasks: dict[str, MissionTask] = {}
        for position, entry in enumerate(item["tasks"], start=1):
            tasks[entry["key"]] = MissionTask(
                mission_id=mission.id,
                agent_id=self._agents[entry["agent"]].id,
                plan_version=1,
                key=entry["key"],
                position=position,
                title=entry["title"],
                description=entry["description"],
                acceptance_criteria=entry["acceptance_criteria"],
                required=entry["required"],
                status=entry["status"],
                error_message=entry["error_message"],
                completed_at=mission.finished_at if entry["status"] == "completed" else None,
                depends_on=[tasks[key] for key in entry["depends_on"]],
            )
            self._db.add(tasks[entry["key"]])
        self._db.flush()
        for run in item["runs"]:
            self._add_run(run, mission, tasks.get(run["task"]) if run["task"] else None)
        for entry in item["events"]:
            self._db.add(
                MissionEvent(
                    mission_id=mission.id,
                    kind=entry["kind"],
                    message=entry["message"],
                    created_at=self._moved(entry["created_at"]),
                )
            )
            # O id crescente é a ordem da linha do tempo.
            self._db.flush()

    def _add_run(
        self, item: dict[str, Any], mission: Mission | None = None, task: MissionTask | None = None
    ) -> AgentRun:
        # Dados oficiais mostram quando foram coletados: essa data não muda.
        keep = item.get("keep_dates", False)
        run_id = uuid4()
        # Quem trabalhou estava em atividade.
        self._agents[item["agent"]].status = "active"
        created = self._moved(item["created_at"], keep=keep)
        assert created  # noqa: S101
        run = AgentRun(
            id=run_id,
            organization_id=self._user.organization_id,
            agent_id=self._agents[item["agent"]].id,
            requested_by=self._user.id,
            root_run_id=run_id,
            mission_id=mission.id if mission else None,
            mission_task_id=task.id if task else None,
            purpose=item["purpose"],
            attempt=item.get("version", 1),
            status=item["status"],
            objective=item["objective"],
            result=self._with_documents(item["result"]),
            error_message=item["error_message"],
            provider="demo",
            model=MODEL,
            definition_version=item["definition_version"],
            instructions_hash="demo",
            deadline_at=created + timedelta(minutes=15),
            created_at=created,
            finished_at=self._moved(item["finished_at"], keep=keep),
            confidential=item["confidential"],
            memories=[
                {"ref": memory["ref"], "id": str(self._memories[memory["ref"]])}
                for memory in item["memories"]
            ],
        )
        self._db.add(run)
        self._db.flush()
        for position, step in enumerate(item["steps"], start=1):
            values = {**step, "result": self._with_documents(step["result"])}
            values["arguments"] = self._with_documents(step["arguments"])
            self._db.add(
                AgentRunStep(run_id=run.id, position=position, created_at=created, **values)
            )
        self._add_usage(run, item["usage"])
        for position, approval in enumerate(item["approvals"], start=1):
            self._add_approval(run, position, approval)
        self._db.flush()
        return run

    def _add_usage(self, run: AgentRun, usage: dict[str, Any]) -> None:
        calls = usage["calls"]
        assert run.finished_at  # noqa: S101
        seconds = (run.finished_at - run.created_at).total_seconds()
        for number in range(calls):
            last = number == calls - 1

            def part(total: Any, last: bool = last) -> Any:
                each = total // calls if isinstance(total, int) else round(total / calls, 6)
                return total - each * (calls - 1) if last else each

            self._db.add(
                LlmUsage(
                    organization_id=run.organization_id,
                    run_id=run.id,
                    agent_id=run.agent_id,
                    provider="demo",
                    model=MODEL,
                    input_tokens=part(usage["input_tokens"]),
                    output_tokens=part(usage["output_tokens"]),
                    cached_tokens=0,
                    cache_write_tokens=0,
                    reasoning_tokens=0,
                    estimated_cost=part(Decimal(usage["cost"])),
                    latency_ms=int(seconds * 1000 / calls),
                    status="ok",
                    created_at=run.created_at + timedelta(seconds=seconds * number / calls),
                )
            )

    def _add_approval(self, run: AgentRun, position: int, item: dict[str, Any]) -> None:
        payload = {name: item[name] for name in ("destination", "subject", "content", "route")}
        decided = item["status"] == "executed"
        self._db.add(
            ApprovalRequest(
                organization_id=run.organization_id,
                agent_id=run.agent_id,
                run_id=run.id,
                position=position,
                action_type=item["action_type"],
                description=item["description"],
                reason=item["reason"],
                payload=payload,
                payload_hash=payload_hash(run.organization_id, item["action_type"], payload),
                risk=item["risk"],
                risk_reasons=item["risk_reasons"],
                status=item["status"],
                expires_at=datetime.now(UTC) + timedelta(days=_APPROVAL_DAYS),
                decided_by=self._user.id if decided else None,
                decided_at=run.finished_at if decided else None,
                finished_at=run.finished_at if item["status"] != "pending" else None,
                outcome=item["outcome"],
                created_at=run.finished_at,
            )
        )
