"""Executa um agente: chama o modelo, atende às ferramentas permitidas e valida a resposta.

Nenhuma transação fica aberta enquanto o modelo responde. Cada passo é gravado ao terminar.
"""

import json
import logging
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import exists, select, update
from sqlalchemy.orm import Session, joinedload, sessionmaker

from backend.agents.contracts import (
    BRIEF,
    REQUEST_SOURCE,
    AgentOutput,
    Contract,
    RunOutput,
)
from backend.agents.definition import AgentDefinition, fingerprint
from backend.agents.models import (
    AgentRun,
    AgentRunStep,
    LlmUsage,
    RunPurpose,
    RunStatus,
    StepStatus,
)
from backend.agents.tools import TOOLS, DelegateArguments, ToolContext
from backend.agents.usage import spent_last_24h
from backend.ai.ports import (
    Message,
    ModelError,
    ModelProvider,
    ModelRequest,
    ModelResponse,
    TokenUsage,
    ToolCall,
    ToolResult,
    UserMessage,
)
from backend.ai.pricing import PRICES
from backend.approvals.policy import CRITICAL
from backend.approvals.service import ApprovalService
from backend.audit.service import record_audit, record_security_event
from backend.core.context import correlation_id
from backend.core.errors import AppError
from backend.core.logging import redact
from backend.integrations.contracts import Arguments
from backend.integrations.gateway import DataGateway
from backend.knowledge.access import agent_reader
from backend.knowledge.service import KnowledgeService
from backend.organization.models import Agent
from backend.skills.contracts import SkillError
from backend.skills.executor import execute as execute_skill
from backend.skills.registry import load_skills
from backend.skills.service import disabled_skills

logger = logging.getLogger(__name__)

_MAX_CALL_SECONDS = 180
# Uma conclusão completa cabe aqui. Com menos, a resposta sairia cortada depois de paga.
_MIN_OUTPUT_TOKENS = 4096
_ATTEMPTS = 3
_BUDGET_LOCK = threading.Lock()
# Quem confere o trabalho dos outros julga só o que está escrito, sem lembranças.
_WITHOUT_MEMORY: tuple[RunPurpose, ...] = ("plan_review", "review")


class RunStopped(Exception):
    """Encerramento previsto: limite atingido, cancelamento ou falha do provedor."""

    def __init__(self, code: str, message: str, status: RunStatus = "failed") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass
class Budget:
    """O gasto de quem recebe uma tarefa também conta para quem a delegou."""

    limit: Decimal
    parent: "Budget | None" = None
    spent: Decimal = Decimal(0)

    @property
    def remaining(self) -> Decimal:
        own = self.limit - self.spent
        return min(own, self.parent.remaining) if self.parent else own

    def charge(self, cost: Decimal) -> None:
        budget: Budget | None = self
        # As tarefas de uma missão rodam ao mesmo tempo e dividem o mesmo orçamento.
        with _BUDGET_LOCK:
            while budget:
                budget.spent += cost
                budget = budget.parent


@dataclass(frozen=True)
class Assignment:
    """Vínculo de uma execução com a missão que a pediu."""

    mission_id: UUID
    purpose: RunPurpose
    attempt: int
    budget: Budget
    is_stopped: Callable[[], bool]
    # O que a pessoa escreveu. O pedido de uma etapa é montado pela NEXUS e por outros agentes.
    request: str
    task_id: UUID | None = None


@dataclass(frozen=True)
class RunOutcome:
    run_id: UUID
    status: RunStatus
    output: RunOutput | None
    code: str | None
    message: str | None
    confidential: bool = False


@dataclass
class Job:
    run_id: UUID
    root_run_id: UUID
    organization_id: UUID
    requested_by: UUID
    requester_permissions: frozenset[str]
    agent: Agent
    definition: AgentDefinition
    instructions: str
    objective: str
    model: str
    deadline: datetime
    budget: Budget
    # Quantos níveis de delegação ainda são permitidos a partir daqui.
    depth_left: int
    # Só o texto da pessoa pode indicar destinatários de uma ação.
    request: str
    tools: Sequence[str]
    skills: Sequence[str]
    contract: Contract = BRIEF
    briefing: dict[str, Any] | None = None
    assignment: Assignment | None = None
    steps: int = 0
    tokens: int = 0
    delegated: int = 0
    sources: set[str] = field(default_factory=lambda: {REQUEST_SOURCE})
    # O texto de cada consulta, para as skills conferirem números e trechos.
    texts: dict[str, str] = field(default_factory=dict)
    # Consultas cujo resultado depende de números sem fonte.
    premises: set[str] = field(default_factory=set)
    memories: list[dict[str, str]] = field(default_factory=list)
    confidential: bool = False


class AgentRuntime:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        provider: ModelProvider,
        registry: dict[str, AgentDefinition],
        gateway: DataGateway,
        approvals: ApprovalService,
        knowledge: KnowledgeService,
        *,
        default_model: str,
        budget_24h: Decimal,
        retry_seconds: float = 2,
    ) -> None:
        self._sessions = session_factory
        self._provider = provider
        self._registry = registry
        self._gateway = gateway
        self._approvals = approvals
        self._knowledge = knowledge
        self._default_model = default_model
        self._budget_24h = budget_24h
        self._retry_seconds = retry_seconds

    def prepare(
        self,
        db: Session,
        *,
        agent: Agent,
        objective: str,
        requested_by: UUID,
        requester_permissions: frozenset[str],
        parent: Job | None = None,
        assignment: Assignment | None = None,
        contract: Contract = BRIEF,
        tools: Sequence[str] | None = None,
        without_skills: bool = False,
        briefing: dict[str, Any] | None = None,
        sources: frozenset[str] = frozenset(),
        queued: AgentRun | None = None,
    ) -> Job:
        """Registra a execução na transação de quem chama. Só `execute` fala com o modelo.

        `queued` é uma execução que a API já registrou e que este processo vai começar agora.
        """
        definition = self._registry[agent.employee_code]
        instructions = definition.instructions(
            name=agent.name, mission=agent.mission, department=agent.department.name
        )
        deadline = datetime.now(UTC) + timedelta(seconds=definition.limits.timeout_seconds)
        depth = definition.delegation.max_depth if definition.delegation else 0
        run_id = queued.id if queued else uuid4()
        skills: list[str] = []
        if not without_skills:
            disabled = disabled_skills(db, agent.id)
            skills = [name for name in definition.skills if name not in disabled]
        # Uma fonte desligada ou sem chave não é oferecida: o agente não gasta uma consulta nela.
        connected = self._gateway.available(db, agent.organization_id)
        offered = [
            name
            for name in (definition.tools if tools is None else tools)
            if (source := TOOLS[name].connector) is None or source in connected
        ]
        shared = parent.budget if parent else assignment.budget if assignment else None
        job = Job(
            run_id=run_id,
            root_run_id=parent.root_run_id if parent else run_id,
            organization_id=agent.organization_id,
            requested_by=requested_by,
            requester_permissions=requester_permissions,
            agent=agent,
            definition=definition,
            instructions=instructions,
            objective=objective,
            model=definition.model or self._default_model,
            deadline=min(deadline, parent.deadline) if parent else deadline,
            budget=Budget(definition.limits.max_cost_usd, shared),
            depth_left=min(depth, parent.depth_left - 1) if parent else depth,
            request=parent.request if parent else assignment.request if assignment else objective,
            tools=offered,
            skills=skills,
            contract=contract,
            briefing=briefing,
            assignment=assignment,
            sources={REQUEST_SOURCE, *sources},
        )
        if not assignment or assignment.purpose not in _WITHOUT_MEMORY:
            recalled = self._knowledge.recall(
                db, agent_reader(db, agent, requester_permissions), job.request
            )
        else:
            recalled = []
        # Uma etapa recebe o trabalho das anteriores, e com ele o que elas leram.
        job.confidential = bool(parent and parent.confidential) or bool(
            assignment
            and db.scalar(
                select(
                    exists().where(
                        AgentRun.mission_id == assignment.mission_id, AgentRun.confidential
                    )
                )
            )
        )
        request = objective
        if briefing:
            request += "\n" + json.dumps(briefing, ensure_ascii=False, default=str)
        job.texts = dict.fromkeys(job.sources, request)
        for number, memory in enumerate(recalled, start=1):
            reference = f"M{number}"
            job.memories.append({"ref": reference, "tipo": memory.kind, "texto": memory.content})
            job.sources.add(reference)
            job.texts[reference] = memory.content
        memories = [
            {"ref": f"M{number}", "id": str(memory.id)}
            for number, memory in enumerate(recalled, start=1)
        ]
        if queued:
            # O prazo conta de quando o trabalho começa, e não da espera na fila.
            queued.deadline_at = job.deadline
            queued.memories = memories
            queued.confidential = job.confidential
            return job
        db.add(
            AgentRun(
                id=run_id,
                organization_id=job.organization_id,
                agent_id=agent.id,
                requested_by=requested_by,
                parent_run_id=parent.run_id if parent else None,
                root_run_id=job.root_run_id,
                objective=objective,
                mission_id=assignment.mission_id if assignment else None,
                mission_task_id=assignment.task_id if assignment else None,
                purpose=assignment.purpose if assignment else "direct",
                attempt=assignment.attempt if assignment else 1,
                briefing=redact(briefing) if briefing else None,
                provider=self._provider.name,
                model=job.model,
                definition_version=definition.version,
                instructions_hash=fingerprint(instructions),
                deadline_at=job.deadline,
                correlation_id=correlation_id.get(),
                confidential=job.confidential,
                memories=memories,
            )
        )
        record_audit(
            db,
            organization_id=job.organization_id,
            actor_type="agent" if parent else "system" if assignment else "user",
            actor_id=parent.agent.id if parent else None if assignment else requested_by,
            event_type="agent.run_started",
            entity_type="agent_run",
            entity_id=run_id,
            details={"agent": agent.employee_code, "model": job.model},
        )
        return job

    def execute(self, job: Job) -> RunOutcome:
        output: RunOutput | None = None
        code: str | None = None
        message: str | None = None
        status: RunStatus
        try:
            output = self._converse(job)
            status = output.status
        except RunStopped as stop:
            status, code, message = stop.status, stop.code, stop.message
        except Exception:
            logger.exception("agent_run_crashed", extra={"run_id": str(job.run_id)})
            status, code = "failed", "internal_error"
            message = "A execução falhou por um erro interno. O detalhe está no log da API."
        self._finish(job, status, output, code, message)
        return RunOutcome(job.run_id, status, output, code, message, job.confidential)

    def _converse(self, job: Job) -> RunOutput:
        limits = job.definition.limits
        now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
        text = f"Data atual: {now}\n\nPedido:\n{job.objective}"
        if job.briefing:
            text += f"\n\nDados:\n{json.dumps(job.briefing, ensure_ascii=False, default=str)}"
        if job.memories:
            text += f"\n\nmemorias:\n{json.dumps(job.memories, ensure_ascii=False)}"
        messages: list[Message] = [UserMessage(text)]
        repaired = False
        for iteration in range(1, limits.max_iterations + 1):
            # Na última volta o agente precisa concluir com o que já tem.
            allow_tools = iteration < limits.max_iterations and job.steps < limits.max_tool_calls
            response = self._call_model(job, messages, allow_tools)
            if response.refusal is not None:
                raise RunStopped("model_refusal", "O modelo recusou este pedido.", "blocked")
            if response.truncated:
                raise RunStopped("output_limit", "A resposta passou do tamanho permitido.")
            if response.malformed:
                if repaired:
                    raise RunStopped("invalid_output", "O agente não entregou um resultado válido.")
                repaired = True
                continue
            messages.append(response.turn)
            if response.tool_calls:
                for call in response.tool_calls:
                    messages.append(ToolResult(call.call_id, self._use_tool(job, call)))
                continue
            try:
                output = job.contract.parse(response.text, job.sources)
                if isinstance(output, AgentOutput):
                    output.check_premises(job.premises)
                    output.check_actions(job.definition.actions, job.request)
                return output
            except ValueError as error:
                if repaired:
                    raise RunStopped(
                        "invalid_output", "O agente não entregou um resultado válido."
                    ) from error
                repaired = True
                messages.append(
                    UserMessage(f"Sua resposta foi recusada: {_explain(error)}. Corrija e reenvie.")
                )
        raise RunStopped("iteration_limit", "O agente não concluiu dentro do número de etapas.")

    def _call_model(self, job: Job, messages: list[Message], allow_tools: bool) -> ModelResponse:
        limits = job.definition.limits
        price = PRICES[job.model]
        skills = load_skills()
        tools = [TOOLS[name].spec(name) for name in job.tools]
        tools += [skills[name].spec() for name in job.skills]
        # Estimativa folgada: em português, um token tem cerca de três caracteres.
        estimated_input = (
            len(job.instructions)
            + len(json.dumps([tool.parameters for tool in tools]))
            + len(json.dumps(job.contract.schema))
            + sum(len(_text(message)) for message in messages)
        ) // 2
        for attempt in range(1, _ATTEMPTS + 1):
            self._check_can_continue(job)
            with self._sessions() as db:
                left_today = self._budget_24h - spent_last_24h(db, job.organization_id)
            if job.tokens + estimated_input >= limits.max_total_tokens:
                raise RunStopped("token_limit", "A tarefa atingiu o limite de tokens.")
            available = min(job.budget.remaining, left_today)
            affordable = price.affordable_output(available, estimated_input)
            if affordable < _MIN_OUTPUT_TOKENS:
                if left_today < job.budget.remaining:
                    raise RunStopped(
                        "daily_budget", "O limite de gasto com IA das últimas 24 horas acabou."
                    )
                if job.assignment and job.budget.remaining == job.assignment.budget.remaining:
                    raise RunStopped("mission_budget", "O limite de gasto da missão acabou.")
                raise RunStopped("cost_limit", "A tarefa atingiu o limite de custo.")
            seconds = (job.deadline - datetime.now(UTC)).total_seconds()
            started = time.monotonic()
            try:
                response = self._provider.generate(
                    ModelRequest(
                        model=job.model,
                        instructions=job.instructions,
                        messages=messages,
                        tools=tools,
                        allow_tools=allow_tools,
                        output_schema=job.contract.schema,
                        effort=job.definition.effort,
                        max_output_tokens=min(limits.max_output_tokens, affordable),
                        timeout_seconds=min(max(seconds, 1), _MAX_CALL_SECONDS),
                        max_cost_usd=available,
                    )
                )
            except ModelError as error:
                self._record_usage(job, TokenUsage(), started, error.code)
                if not error.retryable or attempt == _ATTEMPTS:
                    raise RunStopped(error.code, error.message) from error
                time.sleep(self._retry_seconds * 2 ** (attempt - 1))
                continue
            self._record_usage(job, response.usage, started)
            return response
        raise AssertionError("inalcançável")

    def _check_can_continue(self, job: Job) -> None:
        if datetime.now(UTC) >= job.deadline:
            raise RunStopped("timeout", "A tarefa passou do tempo permitido.")
        with self._sessions() as db:
            cancelled = db.scalar(
                select(AgentRun.cancel_requested_at).where(AgentRun.id == job.root_run_id)
            )
            active = db.scalar(select(Agent.status).where(Agent.id == job.agent.id)) == "active"
            running = db.scalar(select(AgentRun.status).where(AgentRun.id == job.run_id))
        if job.assignment and job.assignment.is_stopped():
            raise RunStopped("cancelled", "A missão foi encerrada.", "cancelled")
        if cancelled:
            raise RunStopped("cancelled", "A tarefa foi cancelada.", "cancelled")
        if not active:
            raise RunStopped("agent_paused", "O agente foi pausado.", "cancelled")
        if running != "running":
            raise RunStopped("interrupted", "A execução já tinha sido encerrada.")

    def _use_tool(self, job: Job, call: ToolCall) -> str:
        started = time.monotonic()
        status: StepStatus = "ok"
        child_id: UUID | None = None
        record_id: UUID | None = None
        arguments: Any = None
        result: Any
        tool = TOOLS.get(call.name) if call.name in job.tools else None
        skill = load_skills()[call.name] if call.name in job.skills else None
        needed = {tool.permission} - {None} if tool else set()
        if skill:
            needed = set(skill.metadata.permissions)
        # O agente nunca alcança mais do que a pessoa que fez o pedido.
        allowed = bool(tool or skill) and needed <= job.requester_permissions
        try:
            arguments = json.loads(call.arguments or "{}")
            if not allowed:
                status, result = "denied", "Você não tem permissão para usar esta ferramenta."
            elif job.steps >= job.definition.limits.max_tool_calls:
                status, result = "denied", "O limite de consultas acabou. Conclua com o que tem."
            elif skill:
                result = execute_skill(skill, arguments, job.texts, job.premises)
            elif tool:
                parsed = tool.arguments.model_validate(arguments)
                if tool.connector:
                    assert isinstance(parsed, Arguments)  # noqa: S101
                    parsed.check_request(job.request)
                    # Sem sessão aberta: a fonte pode demorar.
                    sourced = self._gateway.read(job.organization_id, tool.connector, parsed)
                    result, record_id = sourced.payload(), sourced.record_id
                elif tool.run:
                    with self._sessions() as db:
                        context = ToolContext(
                            db,
                            job.organization_id,
                            job.root_run_id,
                            job.run_id,
                            job.agent,
                            agent_reader(db, job.agent, job.requester_permissions),
                            self._knowledge,
                            job.assignment.mission_id if job.assignment else None,
                            job.confidential,
                        )
                        result = tool.run(context, parsed)
                        job.confidential = job.confidential or context.confidential
                else:
                    assert isinstance(parsed, DelegateArguments)  # noqa: S101
                    child_id, status, result = self._delegate(job, parsed)
        except AppError as error:
            status, result = "error", error.message
        except SkillError as error:
            status, result = "error", {"code": error.code, "message": error.message}
        except ValueError as error:
            status, result = "error", f"Argumentos inválidos: {_explain(error)}"

        job.steps += 1
        reference = f"R{job.steps}"
        if status == "ok":
            job.sources.add(reference)
            job.texts[reference] = json.dumps(result, ensure_ascii=False, default=str)
            if skill and "unverified" in result:
                job.premises.add(reference)
        with self._sessions() as db:
            if job.confidential:
                # Antes de o texto ser usado: quem lê a execução já encontra a marca.
                db.execute(
                    update(AgentRun).where(AgentRun.id == job.run_id).values(confidential=True)
                )
            db.add(
                AgentRunStep(
                    run_id=job.run_id,
                    position=job.steps,
                    tool=call.name[:100],
                    skill_version=skill.metadata.version if skill else None,
                    arguments=redact(arguments),
                    result=redact(result),
                    status=status,
                    child_run_id=child_id,
                    data_record_id=record_id,
                    duration_ms=_elapsed(started),
                )
            )
            if not allowed:
                record_security_event(
                    db,
                    event_type="agent.tool_denied",
                    severity="warning",
                    organization_id=job.organization_id,
                    user_id=job.requested_by,
                    details={"run_id": str(job.run_id), "tool": call.name[:100]},
                )
            db.commit()
        key = "data" if status == "ok" else "error"
        payload = {"ref": reference, key: result} if status == "ok" else {key: result}
        return json.dumps(payload, ensure_ascii=False, default=str)

    def _delegate(
        self, job: Job, arguments: DelegateArguments
    ) -> tuple[UUID | None, StepStatus, Any]:
        policy = job.definition.delegation
        if policy is None or job.depth_left < 1:
            return None, "denied", "Nesta tarefa você não pode delegar."
        if job.delegated >= policy.max_tasks:
            return None, "denied", "Você atingiu o limite de tarefas delegadas."
        with self._sessions() as db:
            agent = db.scalar(
                select(Agent)
                .where(
                    Agent.organization_id == job.organization_id,
                    Agent.employee_code == arguments.agent_code.upper(),
                )
                .options(joinedload(Agent.department))
            )
            if agent is None or agent.manager_id != job.agent.id:
                return None, "denied", "Só é possível delegar a um subordinado direto."
            if agent.status != "active" or agent.employee_code not in self._registry:
                return None, "error", f"{agent.name} ainda não está em atividade."
            child = self.prepare(
                db,
                agent=agent,
                objective=arguments.objective,
                requested_by=job.requested_by,
                requester_permissions=job.requester_permissions,
                parent=job,
            )
            db.commit()
        job.delegated += 1
        outcome = self.execute(child)
        job.confidential = job.confidential or outcome.confidential
        if outcome.output is None:
            return child.run_id, "error", f"{agent.name} não concluiu: {outcome.message}"
        return child.run_id, "ok", {"agent": agent.employee_code, **outcome.output.model_dump()}

    def _record_usage(
        self, job: Job, usage: TokenUsage, started: float, error_code: str | None = None
    ) -> None:
        cost = usage.reported_cost
        if cost is None:
            cost = PRICES[job.model].cost(usage)
        job.budget.charge(cost)
        job.tokens += usage.input_tokens + usage.output_tokens
        with self._sessions() as db:
            db.add(
                LlmUsage(
                    organization_id=job.organization_id,
                    run_id=job.run_id,
                    agent_id=job.agent.id,
                    provider=self._provider.name,
                    model=job.model,
                    input_tokens=usage.input_tokens,
                    output_tokens=usage.output_tokens,
                    cached_tokens=usage.cached_tokens,
                    cache_write_tokens=usage.cache_write_tokens,
                    reasoning_tokens=usage.reasoning_tokens,
                    estimated_cost=cost,
                    latency_ms=_elapsed(started),
                    status="error" if error_code else "ok",
                    error_code=error_code,
                )
            )
            db.commit()

    def _finish(
        self,
        job: Job,
        status: RunStatus,
        output: RunOutput | None,
        code: str | None,
        message: str | None,
    ) -> None:
        with self._sessions() as db:
            # Se a execução já foi encerrada por outro caminho, aquele registro vale.
            closed = db.scalar(
                update(AgentRun)
                .where(AgentRun.id == job.run_id, AgentRun.status == "running")
                .values(
                    status=status,
                    result=redact(output.model_dump(mode="json")) if output else None,
                    error_code=code,
                    error_message=message,
                    finished_at=datetime.now(UTC),
                )
                .returning(AgentRun.id)
            )
            if closed:
                record_audit(
                    db,
                    organization_id=job.organization_id,
                    actor_type="agent",
                    actor_id=job.agent.id,
                    event_type="agent.run_finished",
                    entity_type="agent_run",
                    entity_id=job.run_id,
                    details={
                        "agent": job.agent.employee_code,
                        "status": status,
                        "error_code": code,
                        "estimated_cost_usd": str(job.budget.spent),
                    },
                )
                # Em uma missão, as ações só são pedidas depois da revisão. As de uma tarefa
                # delegada voltam para quem delegou, que decide se as inclui.
                direct = job.assignment is None and job.root_run_id == job.run_id
                if direct and isinstance(output, AgentOutput):
                    # Quem recusou a tarefa não pede nada, mas a ação crítica que motivou a
                    # recusa fica registrada, já bloqueada.
                    self._approvals.propose(
                        db,
                        agent=job.agent,
                        run_id=job.run_id,
                        mission_id=None,
                        actions=[
                            action
                            for action in output.proposed_actions
                            if status != "blocked" or action.type in CRITICAL
                        ],
                    )
            db.commit()


def _elapsed(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _text(message: Message) -> str:
    match message:
        case UserMessage(text):
            return text
        case ToolResult(_, output):
            return output
        case _:
            return json.dumps(message.items)


def _explain(error: ValueError) -> str:
    if isinstance(error, ValidationError):
        return "; ".join(
            f"{'.'.join(str(part) for part in item['loc']) or 'resposta'}: {item['msg']}"
            for item in error.errors()[:5]
        )
    return str(error)
