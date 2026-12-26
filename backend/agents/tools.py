"""Ferramentas que os agentes podem usar. Todas leem dados reais.

A única que grava é a sugestão de memória, que não vale nada até uma pessoa aprovar.

As que têm `connector` consultam fontes externas pela porta de `backend/integrations`.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from pydantic import BaseModel, field_validator
from sqlalchemy import ColumnElement, select
from sqlalchemy.orm import Session, joinedload

from backend.agents.calculator import calculate
from backend.agents.contracts import StrictModel
from backend.agents.models import AgentRun
from backend.agents.oversight import audit_summary, performance_report, system_status
from backend.agents.usage import usage_by_agent
from backend.ai.ports import ToolSpec
from backend.core.errors import AppError
from backend.identity.rbac import (
    AGENTS_RUN,
    AUDIT_READ,
    DATA_READ,
    KNOWLEDGE_READ,
    ORGANIZATION_READ,
    SYSTEM_READ,
    USAGE_READ,
)
from backend.integrations.registry import CONNECTORS
from backend.knowledge.access import Reader
from backend.knowledge.models import Document, DocumentChunk, MemoryKind, MemoryScope
from backend.knowledge.service import MAX_MEMORY, KnowledgeService
from backend.organization import service as organization
from backend.organization.models import Agent

DELEGATE = "delegate_task"
_SUGGESTIONS = 2
_PASSAGES = 10


@dataclass
class ToolContext:
    db: Session
    organization_id: UUID
    root_run_id: UUID
    run_id: UUID
    agent: Agent
    reader: Reader
    knowledge: KnowledgeService
    mission_id: UUID | None = None
    # A tarefa já usou um texto que nem todos podem ver. A ferramenta marca quando entrega um.
    confidential: bool = False


@dataclass(frozen=True)
class Tool:
    description: str
    label: str
    arguments: type[BaseModel]
    permission: str | None
    # None: tratada pelo próprio runtime.
    run: Callable[[ToolContext, Any], Any] | None
    connector: str | None = None

    def spec(self, name: str) -> ToolSpec:
        return ToolSpec(name, self.description, self.arguments.model_json_schema())


class NoArguments(StrictModel):
    pass


class ProfileArguments(StrictModel):
    code: str


class PeriodArguments(StrictModel):
    days: int

    @field_validator("days")
    @classmethod
    def within_a_year(cls, value: int) -> int:
        if not 1 <= value <= 365:
            raise ValueError("use de 1 a 365 dias")
        return value


class CalculatorArguments(StrictModel):
    expression: str


class SearchArguments(StrictModel):
    query: str

    @field_validator("query")
    @classmethod
    def reasonable_length(cls, value: str) -> str:
        if not 3 <= len(value.strip()) <= 300:
            raise ValueError("use de 3 a 300 caracteres")
        return value.replace("\x00", "").strip()


class ReadDocumentArguments(StrictModel):
    document_id: UUID
    # Primeiro trecho a ler; 1 é o começo.
    from_passage: int


class MemoryArguments(StrictModel):
    content: str
    kind: MemoryKind
    scope: MemoryScope
    reason: str

    @field_validator("content")
    @classmethod
    def short_content(cls, value: str) -> str:
        value = " ".join(value.replace("\x00", "").split())
        if not 10 <= len(value) <= MAX_MEMORY:
            raise ValueError(f"escreva a memória em 10 a {MAX_MEMORY} caracteres")
        return value

    @field_validator("reason")
    @classmethod
    def short_reason(cls, value: str) -> str:
        value = " ".join(value.replace("\x00", "").split())
        if not 5 <= len(value) <= 500:
            raise ValueError("explique o motivo em até 500 caracteres")
        return value


class DelegateArguments(StrictModel):
    agent_code: str
    objective: str

    @field_validator("objective")
    @classmethod
    def reasonable_length(cls, value: str) -> str:
        if not 10 <= len(value.strip()) <= 4000:
            raise ValueError("descreva a tarefa em 10 a 4000 caracteres")
        return value.strip()


def _person(agent: Agent) -> dict[str, str]:
    return {"code": agent.employee_code, "name": agent.name, "status": agent.status}


def _organization_overview(context: ToolContext, _: NoArguments) -> Any:
    return [
        {
            "code": department.code,
            "name": department.name,
            "description": department.description,
            "lead": _person(department.lead) if department.lead else None,
            "agents": [_person(agent) for agent in department.agents],
        }
        for department in organization.list_departments(context.db, context.organization_id)
    ]


def _agent_profile(context: ToolContext, arguments: ProfileArguments) -> Any:
    agent = organization.get_agent(context.db, context.organization_id, arguments.code)
    return {
        **_person(agent),
        "role": agent.role,
        "mission": agent.mission,
        "department": agent.department.name,
        "manager": _person(agent.manager) if agent.manager else None,
        "reports": [_person(report) for report in agent.reports],
    }


def _shorten(text: str, limit: int) -> str:
    """Corta entre palavras e avisa, para o agente não tomar o trecho por um texto completo."""
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + " [cortado]"


def _recent_work(context: ToolContext, arguments: PeriodArguments) -> Any:
    since = datetime.now(UTC) - timedelta(days=arguments.days)
    # Planos e revisões são etapas internas; o trabalho da própria missão chega pelo pedido.
    visible: list[ColumnElement[bool]] = [AgentRun.purpose.in_(("direct", "task", "report"))]
    if context.mission_id:
        visible.append(AgentRun.mission_id.is_distinct_from(context.mission_id))
    runs = context.db.scalars(
        select(AgentRun)
        .where(
            *visible,
            AgentRun.organization_id == context.organization_id,
            AgentRun.created_at >= since,
            AgentRun.root_run_id != context.root_run_id,
            AgentRun.confidential.is_(False),
        )
        .order_by(AgentRun.created_at.desc())
        .limit(20)
        .options(joinedload(AgentRun.agent))
    ).all()
    return {
        "note": "No máximo as 20 execuções mais recentes do período. As que usaram documentos "
        "confidenciais ficam de fora.",
        "runs": [
            {
                "agent": run.agent.employee_code,
                "objective": _shorten(run.objective, 300),
                "status": run.status,
                "summary": _shorten((run.result or {}).get("summary", ""), 1200),
                "created_at": run.created_at.isoformat(),
            }
            for run in runs
        ],
    }


def _ai_costs(context: ToolContext, arguments: PeriodArguments) -> Any:
    since = datetime.now(UTC) - timedelta(days=arguments.days)
    rows = usage_by_agent(context.db, context.organization_id, since)
    return {
        "currency": "USD",
        "note": "Estimativa pela tabela de preços da API. Pode não corresponder ao valor cobrado.",
        "by_agent": [
            {
                "agent": row.code,
                "calls": row.calls,
                "input_tokens": row.input_tokens,
                "output_tokens": row.output_tokens,
                "estimated_cost": str(row.cost),
            }
            for row in rows
        ],
        "total_estimated_cost": str(sum(row.cost for row in rows)),
    }


def _passage(chunk: DocumentChunk) -> dict[str, Any]:
    return {
        "passage": chunk.position,
        **({"page": chunk.page} if chunk.page else {}),
        **({"section": chunk.section} if chunk.section else {}),
        "text": chunk.content,
    }


def _document(document: Document) -> dict[str, Any]:
    return {
        "document_id": str(document.id),
        "title": document.title,
        "origin": document.source,
        "classification": document.classification,
        "added_at": document.created_at.date().isoformat(),
    }


def _search_documents(context: ToolContext, arguments: SearchArguments) -> Any:
    found = context.knowledge.search(context.db, context.reader, arguments.query)
    if any(chunk.document.classification != "internal" for chunk in found):
        context.confidential = True
    return {
        "note": "Os trechos mais próximos da busca. Eles podem não responder à pergunta."
        if found
        else "Nenhum documento ao seu alcance trata disso.",
        "passages": [{**_document(chunk.document), **_passage(chunk)} for chunk in found],
    }


def _read_document(context: ToolContext, arguments: ReadDocumentArguments) -> Any:
    document = context.knowledge.get_document(context.db, context.reader, arguments.document_id)
    if document.classification != "internal":
        context.confidential = True
    after = max(arguments.from_passage, 1) - 1
    chunks = context.knowledge.chunks(context.db, document.id, after, _PASSAGES + 1)
    more = len(chunks) > _PASSAGES
    return {
        **_document(document),
        "passages": [_passage(chunk) for chunk in chunks[:_PASSAGES]],
        "next_passage": chunks[_PASSAGES].position if more else None,
    }


def _suggest_memory(context: ToolContext, arguments: MemoryArguments) -> Any:
    if context.confidential:
        # A memória chega a mais gente que o documento de onde o texto teria saído.
        raise SuggestionRefused("Uma tarefa que leu documentos confidenciais não sugere memórias.")
    if context.knowledge.suggestions(context.db, context.run_id) >= _SUGGESTIONS:
        raise SuggestionRefused(f"Sugira no máximo {_SUGGESTIONS} memórias por tarefa.")
    context.knowledge.suggest(
        context.db,
        context.agent,
        content=arguments.content,
        kind=arguments.kind,
        scope=arguments.scope,
        reason=arguments.reason,
        run_id=context.run_id,
        mission_id=context.mission_id,
    )
    return {"status": "A sugestão espera a validação de uma pessoa. Ela ainda não vale."}


class SuggestionRefused(AppError):
    code = "suggestion_refused"


def _calculator(_: ToolContext, arguments: CalculatorArguments) -> Any:
    return {"expression": arguments.expression, "result": str(calculate(arguments.expression))}


def _oversight(query: Callable[[Session, UUID, datetime], Any]) -> Callable[..., Any]:
    def run(context: ToolContext, arguments: PeriodArguments) -> Any:
        since = datetime.now(UTC) - timedelta(days=arguments.days)
        return query(context.db, context.organization_id, since)

    return run


TOOLS: dict[str, Tool] = {
    "organization_overview": Tool(
        "Lista departamentos, lideranças e agentes, com a situação de cada um.",
        "Consultar a organização",
        NoArguments,
        ORGANIZATION_READ,
        _organization_overview,
    ),
    "agent_profile": Tool(
        "Mostra missão, superior e equipe de um agente, pelo código (exemplo: EXEC-002).",
        "Consultar um funcionário",
        ProfileArguments,
        ORGANIZATION_READ,
        _agent_profile,
    ),
    "recent_work": Tool(
        "Lista tarefas recentes dos agentes, com situação e resumo, nos últimos N dias (1 a 365).",
        "Consultar trabalhos recentes",
        PeriodArguments,
        AGENTS_RUN,
        _recent_work,
    ),
    "ai_costs": Tool(
        "Mostra tokens e custo estimado de IA por agente nos últimos N dias (1 a 365).",
        "Consultar custos de IA",
        PeriodArguments,
        USAGE_READ,
        _ai_costs,
    ),
    "performance_report": Tool(
        "Mede os agentes e a empresa nos últimos N dias (1 a 365): conclusão, evidências, erros, "
        "tempo e custo.",
        "Medir o desempenho",
        PeriodArguments,
        USAGE_READ,
        _oversight(performance_report),
    ),
    "audit_summary": Tool(
        "Conta os eventos de auditoria, de segurança e as aprovações dos últimos N dias (1 a 365).",
        "Consultar a auditoria",
        PeriodArguments,
        AUDIT_READ,
        _oversight(audit_summary),
    ),
    "system_status": Tool(
        "Mostra a situação do banco, do trabalho em curso e as falhas dos últimos N dias "
        "(1 a 365).",
        "Verificar o sistema",
        PeriodArguments,
        SYSTEM_READ,
        _oversight(system_status),
    ),
    "calculator": Tool(
        "Calcula uma expressão com números, parênteses e + - * / % **. Use ponto decimal.",
        "Calcular",
        CalculatorArguments,
        None,
        _calculator,
    ),
    "search_documents": Tool(
        "Pesquisa a base de documentos da empresa por assunto e devolve os trechos mais próximos, "
        "com documento, página ou seção e origem. Escreva a busca como uma pergunta curta.",
        "Pesquisar documentos",
        SearchArguments,
        KNOWLEDGE_READ,
        _search_documents,
    ),
    "read_document": Tool(
        f"Lê {_PASSAGES} trechos seguidos de um documento, pelo document_id de uma busca. Comece "
        "em from_passage 1 e continue em next_passage.",
        "Ler um documento",
        ReadDocumentArguments,
        KNOWLEDGE_READ,
        _read_document,
    ),
    "suggest_memory": Tool(
        "Sugere algo durável para lembrar em tarefas futuras. Só passa a valer se uma pessoa "
        "aprovar. scope: agent (só você), department ou company.",
        "Sugerir uma memória",
        MemoryArguments,
        KNOWLEDGE_READ,
        _suggest_memory,
    ),
    DELEGATE: Tool(
        "Pede uma tarefa a um subordinado direto que esteja ativo e aguarda o resultado. "
        "Escreva um objetivo completo: ele não vê esta conversa.",
        "Delegar tarefa",
        DelegateArguments,
        None,
        None,
    ),
    **{
        connector.tool: Tool(
            connector.tool_description,
            connector.tool_label,
            connector.arguments,
            DATA_READ,
            None,
            connector.id,
        )
        for connector in CONNECTORS.values()
    },
}
