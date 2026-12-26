"""Importa todos os modelos para que o Alembic enxergue o metadata completo."""

from backend.agents.models import AgentRun, AgentRunStep, LlmUsage
from backend.approvals.models import ApprovalPolicy, ApprovalRequest
from backend.audit.models import AuditLog, SecurityEvent
from backend.core.database import Base
from backend.identity.models import Organization, Permission, Role, User, UserSession
from backend.integrations.models import DataRecord, IntegrationCall, IntegrationSetting
from backend.knowledge.models import AgentMemory, Document, DocumentChunk, DocumentDepartment
from backend.missions.models import (
    Mission,
    MissionEvent,
    MissionTask,
    MissionTaskDependency,
)
from backend.organization.models import Agent, Department
from backend.skills.models import AgentSkill, SkillVersion

__all__ = [
    "Agent",
    "AgentMemory",
    "AgentRun",
    "AgentRunStep",
    "AgentSkill",
    "ApprovalPolicy",
    "ApprovalRequest",
    "AuditLog",
    "Base",
    "DataRecord",
    "Department",
    "Document",
    "DocumentChunk",
    "DocumentDepartment",
    "IntegrationCall",
    "IntegrationSetting",
    "LlmUsage",
    "Mission",
    "MissionEvent",
    "MissionTask",
    "MissionTaskDependency",
    "Organization",
    "Permission",
    "Role",
    "SecurityEvent",
    "SkillVersion",
    "User",
    "UserSession",
]
