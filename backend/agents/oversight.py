"""O que auditoria e tecnologia consultam sobre a própria NEXUS: só contagens e situações.

Nenhuma consulta devolve o conteúdo de tarefas, documentos ou registros. Quem audita sabe o que
aconteceu e onde procurar, sem que um texto confidencial passe por aqui.
"""

from dataclasses import asdict
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.agents.models import AgentRun, LlmUsage
from backend.approvals.models import ApprovalRequest
from backend.audit.models import AuditLog, SecurityEvent
from backend.integrations.models import IntegrationCall
from backend.missions.models import Mission
from backend.observability.metrics import Share, performance
from backend.observability.metrics import agent_performance as by_agent


def _rate(share: Share) -> dict[str, Any]:
    rate = round(share.part / share.total * 100, 1) if share.total else None
    return {"part": share.part, "total": share.total, "percent": rate}


def performance_report(db: Session, organization_id: UUID, since: datetime) -> dict[str, Any]:
    agents = by_agent(db, organization_id, since)
    general = performance(db, organization_id, since, agents)
    return {
        "note": "Só tarefas encerradas. Com poucas tarefas, uma taxa não diz muito: olhe o total.",
        "company": {
            name: _rate(value) if isinstance(value, Share) else value
            for name, value in vars(general).items()
        },
        "agents": [asdict(item) for item in agents],
    }


def audit_summary(db: Session, organization_id: UUID, since: datetime) -> dict[str, Any]:
    events = db.execute(
        select(
            AuditLog.event_type,
            AuditLog.actor_type,
            func.count(),
            func.max(AuditLog.created_at),
        )
        .where(AuditLog.organization_id == organization_id, AuditLog.created_at >= since)
        .group_by(AuditLog.event_type, AuditLog.actor_type)
        .order_by(func.count().desc())
    )
    security = db.execute(
        select(
            SecurityEvent.event_type,
            SecurityEvent.severity,
            func.count(),
            func.max(SecurityEvent.created_at),
        )
        .where(SecurityEvent.organization_id == organization_id, SecurityEvent.created_at >= since)
        .group_by(SecurityEvent.event_type, SecurityEvent.severity)
        .order_by(func.count().desc())
    )
    approvals = db.execute(
        select(
            ApprovalRequest.status,
            func.count(),
            func.count().filter(ApprovalRequest.decided_by.is_not(None)),
        )
        .where(
            ApprovalRequest.organization_id == organization_id,
            ApprovalRequest.created_at >= since,
        )
        .group_by(ApprovalRequest.status)
    )
    return {
        "note": "Contagens do registro de auditoria. Os detalhes ficam na página de auditoria. "
        "Tentativas de entrar com um e-mail que não existe não pertencem a nenhuma empresa e não "
        "aparecem aqui.",
        "events": [
            {"event": event, "actor": actor, "count": count, "last_at": last.isoformat()}
            for event, actor, count, last in events
        ],
        "security_events": [
            {"event": event, "severity": severity, "count": count, "last_at": last.isoformat()}
            for event, severity, count, last in security
        ],
        "approvals": [
            {"status": status, "count": count, "decided_by_a_person": decided}
            for status, count, decided in approvals
        ],
    }


def system_status(db: Session, organization_id: UUID, since: datetime) -> dict[str, Any]:
    def problems(model: Any, status: Any, label: Any, *failed: str) -> list[dict[str, Any]]:
        rows = db.execute(
            select(label, model.error_code, func.count(), func.max(model.created_at))
            .where(
                model.organization_id == organization_id,
                model.created_at >= since,
                status.in_(failed),
            )
            .group_by(label, model.error_code)
            .order_by(func.count().desc())
            .limit(20)
        )
        return [
            {"where": where, "error": code, "count": count, "last_at": last.isoformat()}
            for where, code, count, last in rows
        ]

    working = db.execute(
        select(
            select(func.count())
            .where(AgentRun.organization_id == organization_id, AgentRun.status == "running")
            .scalar_subquery(),
            select(func.count())
            .where(
                Mission.organization_id == organization_id,
                Mission.finished_at.is_(None),
            )
            .scalar_subquery(),
        )
    ).one()
    return {
        "note": "Mede o que a NEXUS registra. Não vê processador, memória, disco nem servidores.",
        "database": {
            "version": db.scalar(text("SELECT current_setting('server_version')")),
            "schema": db.scalar(text("SELECT version_num FROM alembic_version")),
            "size_mb": db.scalar(text("SELECT pg_database_size(current_database()) / 1048576")),
        },
        "running_tasks": working[0],
        "open_missions": working[1],
        "agent_failures": problems(AgentRun, AgentRun.status, AgentRun.purpose, "failed"),
        "model_failures": problems(LlmUsage, LlmUsage.status, LlmUsage.model, "error"),
        "integration_failures": problems(
            IntegrationCall, IntegrationCall.status, IntegrationCall.connector, "error"
        ),
    }
