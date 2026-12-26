"""Quadro de cargos versionado em YAML e sua aplicação idempotente ao banco."""

from functools import lru_cache
from pathlib import Path
from typing import Self
from uuid import UUID

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.audit.service import record_audit
from backend.identity.models import Organization
from backend.organization.models import Agent, AgentRole, Department

_CATALOG_FILE = Path(__file__).resolve().parents[2] / "database" / "seeds" / "organization.yaml"


class _Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DepartmentEntry(_Entry):
    code: str = Field(pattern=r"^[A-Z]{2,4}$")
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=500)
    lead: str


class AgentEntry(_Entry):
    code: str = Field(pattern=r"^[A-Z]{2,4}-\d{3}$")
    name: str = Field(min_length=1, max_length=150)
    role: AgentRole
    department: str
    reports_to: str | None = None
    mission: str = Field(min_length=1, max_length=500)


class Catalog(_Entry):
    departments: list[DepartmentEntry]
    agents: list[AgentEntry]

    @model_validator(mode="after")
    def check_references(self) -> Self:
        departments = {entry.code for entry in self.departments}
        agents = {entry.code: entry for entry in self.agents}
        if len(departments) != len(self.departments) or len(agents) != len(self.agents):
            raise ValueError("há códigos repetidos no quadro")
        for department in self.departments:
            if department.lead not in agents:
                raise ValueError(f"{department.code}: liderança {department.lead} não existe")
        for agent in self.agents:
            if agent.department not in departments:
                raise ValueError(f"{agent.code}: departamento {agent.department} não existe")
            visited = {agent.code}
            manager = agent.reports_to
            while manager is not None:
                if manager not in agents:
                    raise ValueError(f"{agent.code}: superior {manager} não existe")
                if manager in visited:
                    raise ValueError(f"{agent.code}: a hierarquia forma um ciclo")
                visited.add(manager)
                manager = agents[manager].reports_to
        if sum(agent.reports_to is None for agent in self.agents) != 1:
            raise ValueError("o quadro precisa ter exatamente um cargo no topo")
        return self


@lru_cache
def load_catalog() -> Catalog:
    return Catalog.model_validate(yaml.safe_load(_CATALOG_FILE.read_text(encoding="utf-8")))


def sync_catalog(db: Session, organization_id: UUID) -> int:
    """Cria o que falta e atualiza o que mudou. Nunca remove nem altera a situação de um cargo."""
    catalog = load_catalog()
    departments = {
        row.code: row
        for row in db.scalars(
            select(Department).where(Department.organization_id == organization_id)
        )
    }
    agents = {
        row.employee_code: row
        for row in db.scalars(select(Agent).where(Agent.organization_id == organization_id))
    }

    for position, entry in enumerate(catalog.departments):
        department = departments.get(entry.code)
        if department is None:
            department = Department(organization_id=organization_id, code=entry.code)
            departments[entry.code] = department
            db.add(department)
        _assign(department, name=entry.name, description=entry.description, position=position)
    changed = _flush(db)

    for item in catalog.agents:
        agent = agents.get(item.code)
        if agent is None:
            agent = Agent(organization_id=organization_id, employee_code=item.code)
            agents[item.code] = agent
            db.add(agent)
        _assign(
            agent,
            name=item.name,
            role=item.role,
            mission=item.mission,
            department_id=departments[item.department].id,
        )
    changed += _flush(db)

    # Só agora todos os ids existem para ligar a hierarquia.
    for item in catalog.agents:
        manager_id = agents[item.reports_to].id if item.reports_to else None
        _assign(agents[item.code], manager_id=manager_id)
    for entry in catalog.departments:
        _assign(departments[entry.code], lead_id=agents[entry.lead].id)
    return changed + _flush(db)


def sync_all_organizations(db: Session) -> int:
    total = 0
    for organization_id in db.scalars(select(Organization.id)).all():
        changed = sync_catalog(db, organization_id)
        if changed:
            record_audit(
                db,
                organization_id=organization_id,
                actor_type="system",
                event_type="organization.catalog_synced",
                entity_type="organization",
                entity_id=organization_id,
                details={"changes": changed},
            )
        total += changed
    db.commit()
    return total


def _assign(row: Department | Agent, **values: object) -> None:
    for name, value in values.items():
        if getattr(row, name) != value:
            setattr(row, name, value)


def _flush(db: Session) -> int:
    changed = len(db.new) + sum(db.is_modified(row) for row in db.dirty)
    db.flush()
    return changed
