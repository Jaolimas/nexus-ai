"""Casos de uso das skills que dependem do banco: versões, liberação por agente e uso."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.audit.service import record_audit
from backend.core.errors import Conflict
from backend.identity.models import User
from backend.organization.models import Agent
from backend.skills.models import AgentSkill, SkillVersion
from backend.skills.registry import load_skills


@dataclass(frozen=True)
class SkillUsage:
    uses: int = 0
    failures: int = 0
    last_used_at: datetime | None = None


def disabled_skills(db: Session, agent_id: UUID) -> set[str]:
    return set(
        db.scalars(
            select(AgentSkill.skill_code).where(
                AgentSkill.agent_id == agent_id, AgentSkill.enabled.is_(False)
            )
        )
    )


def set_skill(db: Session, user: User, agent: Agent, code: str, enabled: bool) -> None:
    """Só desliga e religa o que a definição do agente já autoriza; nunca acrescenta."""
    choice = db.get(AgentSkill, (agent.id, code))
    if enabled == (choice is None or choice.enabled):
        return
    if choice is None:
        choice = AgentSkill(agent_id=agent.id, skill_code=code)
        db.add(choice)
    choice.enabled = enabled
    choice.updated_by = user.id
    record_audit(
        db,
        organization_id=user.organization_id,
        actor_type="user",
        actor_id=user.id,
        event_type="agent.skill_enabled" if enabled else "agent.skill_disabled",
        entity_type="agent",
        entity_id=agent.id,
        details={"agent": agent.employee_code, "skill": code},
    )
    db.commit()


def sync_versions(db: Session) -> int:
    """Registra as versões novas. Recusa mudança de conteúdo sem número novo de versão."""
    known = {
        (row.skill_code, row.version): row.fingerprint for row in db.scalars(select(SkillVersion))
    }
    added = 0
    for code, skill in load_skills().items():
        version = skill.metadata.version
        recorded = known.get((code, version))
        if recorded is None:
            db.add(
                SkillVersion(
                    skill_code=code,
                    version=version,
                    fingerprint=skill.fingerprint,
                    input_schema=skill.input_schema,
                    output_schema=skill.output_schema,
                )
            )
            added += 1
        elif recorded != skill.fingerprint:
            raise Conflict(
                f"A skill {code} mudou e continua na versão {version}. Aumente `version` em "
                f"backend/skills/{code}/metadata.yaml e rode `python -m backend.skills.build`."
            )
    db.commit()
    return added


def versions(db: Session, code: str) -> Sequence[SkillVersion]:
    return db.scalars(
        select(SkillVersion)
        .where(SkillVersion.skill_code == code)
        .order_by(SkillVersion.version.desc())
    ).all()


def usage(db: Session, organization_id: UUID) -> dict[str, SkillUsage]:
    # Importado aqui porque o motor de agentes também usa este módulo.
    from backend.agents.models import AgentRun, AgentRunStep

    rows = db.execute(
        select(
            AgentRunStep.tool,
            func.count(),
            func.count().filter(AgentRunStep.status != "ok"),
            func.max(AgentRunStep.created_at),
        )
        .join(AgentRun, AgentRun.id == AgentRunStep.run_id)
        .where(AgentRun.organization_id == organization_id, AgentRunStep.skill_version.is_not(None))
        .group_by(AgentRunStep.tool)
    )
    return {code: SkillUsage(uses, failures, last) for code, uses, failures, last in rows}
