"""O rastro de uma missão ou tarefa: cada etapa, chamada ao modelo, consulta e aprovação.

Nada é medido à parte. O rastro é montado com o que a execução já grava, então ele sempre
concorda com o custo e o histórico mostrados no resto da NEXUS.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from backend.agents.models import AgentRun, LlmUsage, RunPurpose
from backend.approvals.models import ApprovalRequest
from backend.approvals.policy import SPECS
from backend.missions.models import Mission

SpanKind = Literal["mission", "agent", "model", "tool", "approval"]

PURPOSES: dict[RunPurpose, str] = {
    "direct": "Tarefa",
    "plan": "Plano",
    "plan_review": "Validação do plano",
    "task": "Tarefa da missão",
    "review": "Revisão",
    "report": "Relatório",
}


@dataclass(frozen=True)
class Span:
    id: UUID
    parent_id: UUID | None
    kind: SpanKind
    name: str
    status: str
    started_at: datetime
    # None: ainda em andamento.
    ended_at: datetime | None
    agent: str | None = None
    # O texto do erro, quando houve.
    detail: str | None = None
    model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost: Decimal | None = None


@dataclass(frozen=True)
class Trace:
    id: UUID
    correlation_id: UUID | None
    spans: list[Span] = field(default_factory=list)


def mission_trace(db: Session, mission: Mission) -> Trace:
    trace = Trace(mission.id, mission.correlation_id)
    trace.spans.append(
        Span(
            mission.id,
            None,
            "mission",
            "Missão",
            mission.status,
            mission.created_at,
            mission.finished_at,
            detail=mission.message,
        )
    )
    runs = _runs(db, AgentRun.mission_id == mission.id)
    trace.spans.extend(_spans(db, runs, mission.id))
    requests = db.scalars(
        select(ApprovalRequest)
        .where(ApprovalRequest.mission_id == mission.id)
        .options(joinedload(ApprovalRequest.agent))
    ).all()
    trace.spans.extend(_approval(item, mission.id) for item in requests)
    return trace


def run_trace(db: Session, run: AgentRun) -> Trace:
    """A árvore inteira da tarefa, mesmo quando `run` é uma delegação."""
    runs = _runs(db, AgentRun.root_run_id == run.root_run_id)
    trace = Trace(run.root_run_id, run.correlation_id)
    trace.spans.extend(_spans(db, runs, None))
    requests = db.scalars(
        select(ApprovalRequest)
        .where(ApprovalRequest.run_id.in_([item.id for item in runs]))
        .options(joinedload(ApprovalRequest.agent))
    ).all()
    trace.spans.extend(_approval(item, item.run_id) for item in requests)
    return trace


def _runs(db: Session, condition: object) -> Sequence[AgentRun]:
    return db.scalars(
        select(AgentRun)
        .where(condition)  # type: ignore[arg-type]
        .order_by(AgentRun.created_at)
        .options(joinedload(AgentRun.agent), selectinload(AgentRun.steps))
    ).all()


def _spans(db: Session, runs: Sequence[AgentRun], root: UUID | None) -> list[Span]:
    spans: list[Span] = []
    # Uma tarefa delegada fica dentro da consulta que a pediu.
    callers = {step.child_run_id: step.id for run in runs for step in run.steps}
    for run in runs:
        name = PURPOSES[run.purpose]
        spans.append(
            Span(
                run.id,
                callers.get(run.id) or run.parent_run_id or root,
                "agent",
                name if run.attempt == 1 else f"{name}, versão {run.attempt}",
                run.status,
                run.created_at,
                run.finished_at,
                agent=run.agent.name,
                detail=run.error_message,
            )
        )
        spans.extend(
            Span(
                step.id,
                run.id,
                "tool",
                step.tool,
                step.status,
                step.created_at - timedelta(milliseconds=step.duration_ms),
                step.created_at,
                agent=run.agent.name,
            )
            for step in run.steps
        )
    usage = db.scalars(select(LlmUsage).where(LlmUsage.run_id.in_([run.id for run in runs])))
    agents = {run.id: run.agent.name for run in runs}
    spans.extend(
        Span(
            call.id,
            call.run_id,
            "model",
            "Chamada à IA",
            call.status,
            call.created_at - timedelta(milliseconds=call.latency_ms),
            call.created_at,
            agent=agents[call.run_id],
            detail=call.error_code,
            model=call.model,
            input_tokens=call.input_tokens,
            output_tokens=call.output_tokens,
            cost=call.estimated_cost,
        )
        for call in usage
    )
    return sorted(spans, key=lambda span: span.started_at)


def _approval(item: ApprovalRequest, parent: UUID) -> Span:
    ended = item.finished_at or item.decided_at
    return Span(
        item.id,
        parent,
        "approval",
        SPECS[item.action_type].label,
        item.status,
        item.created_at,
        # Uma ação bloqueada já nasce decidida, por outro relógio e milissegundos antes.
        max(ended, item.created_at) if ended else None,
        agent=item.agent.name,
        detail=item.outcome,
    )
