from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select

from apps.api.dependencies.core import AgentsDep, DbDep, require_permission
from apps.api.routes.organization import AgentRef, ReaderDep
from backend.audit.service import record_audit
from backend.core.errors import InvalidRequest, NotFound
from backend.identity.models import UserSession
from backend.identity.rbac import AGENTS_RUN
from backend.organization.models import Agent
from backend.skills import service
from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import Category, Skill, load_skills
from backend.skills.service import SkillUsage

router = APIRouter(prefix="/skills", tags=["skills"])

RunnerDep = Annotated[UserSession, Depends(require_permission(AGENTS_RUN))]


class SkillSummary(BaseModel):
    code: str
    name: str
    category: Category
    description: str
    version: int
    # Agentes com definição pronta que têm esta skill, inclusive os pausados e os com ela desligada.
    agents: list[AgentRef]
    uses: int
    failures: int
    last_used_at: datetime | None


class SkillAgent(AgentRef):
    skill_enabled: bool


class Version(BaseModel):
    version: int
    fingerprint: str
    registered_at: datetime


class SkillDetail(BaseModel):
    code: str
    name: str
    category: Category
    description: str
    version: int
    owner: AgentRef | None
    documentation: str
    instructions: str
    permissions: list[str]
    checks_numbers: bool
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    example: dict[str, Any]
    tests: list[str]
    agents: list[SkillAgent]
    versions: list[Version]
    uses: int
    failures: int
    last_used_at: datetime | None


class SkillTrial(BaseModel):
    arguments: dict[str, Any]
    # Faz o papel do pedido: é a fonte `pedido` em que os números são conferidos.
    text: str = Field(max_length=20_000)


def _find(code: str) -> Skill:
    skill = load_skills().get(code)
    if skill is None:
        raise NotFound("Esta skill não existe.")
    return skill


@router.get("")
def read_skills(db: DbDep, session: ReaderDep, agents: AgentsDep) -> list[SkillSummary]:
    organization_id = session.user.organization_id
    used = service.usage(db, organization_id)
    team = db.scalars(
        select(Agent)
        .where(Agent.organization_id == organization_id, Agent.employee_code.in_(agents.registry))
        .order_by(Agent.employee_code)
    ).all()
    return [
        SkillSummary(
            code=code,
            **skill.metadata.model_dump(include={"name", "category", "description", "version"}),
            agents=[
                AgentRef.from_agent(agent)
                for agent in team
                if code in agents.registry[agent.employee_code].skills
            ],
            **vars(used.get(code, SkillUsage())),
        )
        for code, skill in load_skills().items()
    ]


@router.get("/{code}")
def read_skill(code: str, db: DbDep, session: ReaderDep, agents: AgentsDep) -> SkillDetail:
    skill = _find(code)
    organization_id = session.user.organization_id
    codes = [name for name, item in agents.registry.items() if code in item.skills]
    team = db.scalars(
        select(Agent)
        .where(
            Agent.organization_id == organization_id,
            Agent.employee_code.in_([*codes, skill.metadata.owner]),
        )
        .order_by(Agent.employee_code)
    ).all()
    owner = next((a for a in team if a.employee_code == skill.metadata.owner), None)
    return SkillDetail(
        code=code,
        **skill.metadata.model_dump(
            include={"name", "category", "description", "version", "permissions"}
        ),
        owner=AgentRef.from_agent(owner) if owner else None,
        documentation=skill.documentation,
        instructions=skill.instructions,
        checks_numbers=skill.metadata.check_numbers,
        input_schema=skill.input_schema,
        output_schema=skill.output_schema,
        example=skill.example,
        tests=list(skill.tests),
        agents=[
            SkillAgent(
                **AgentRef.from_agent(agent).model_dump(),
                skill_enabled=code not in service.disabled_skills(db, agent.id),
            )
            for agent in team
            if agent.employee_code in codes
        ],
        versions=[
            Version(version=row.version, fingerprint=row.fingerprint, registered_at=row.created_at)
            for row in service.versions(db, code)
        ],
        **vars(service.usage(db, organization_id).get(code, SkillUsage())),
    )


@router.post("/{code}/try")
def try_skill(code: str, body: SkillTrial, db: DbDep, session: RunnerDep) -> dict[str, Any]:
    """Roda a skill com dados de quem pede. Não usa IA e não entra no uso dos agentes."""
    skill = _find(code)
    try:
        result = execute(skill, body.arguments, {"pedido": body.text})
    except SkillError as error:
        raise InvalidRequest(error.message) from error
    record_audit(
        db,
        organization_id=session.user.organization_id,
        actor_type="user",
        actor_id=session.user.id,
        event_type="skill.tried",
        entity_type="skill",
        details={"skill": code, "version": skill.metadata.version},
    )
    db.commit()
    return result
