"""Respostas estruturadas das etapas de coordenação: plano, validação e revisão."""

from collections.abc import Collection
from typing import Literal

from backend.agents.contracts import BRIEF, AgentOutput, Contract, StrictModel

MIN_TASKS = 3
MAX_TASKS = 6
# Um workflow pronto pode ter mais tarefas: o plano é fixo e já foi testado.
MAX_WORKFLOW_TASKS = 10
MAX_CRITERIA = 5


class PlannedTask(StrictModel):
    key: str
    title: str
    objective: str
    agent_code: str
    depends_on: list[str]
    acceptance_criteria: list[str]
    required: bool


class Plan(StrictModel):
    status: Literal["completed", "blocked"]
    title: str
    summary: str
    tasks: list[PlannedTask]
    limitations: list[str]

    def check(self, agents: Collection[str], most: int = MAX_TASKS) -> None:
        if not self.summary.strip():
            raise ValueError("o resumo está vazio")
        if self.status == "blocked":
            return
        if not 1 <= len(self.title.strip()) <= 120:
            raise ValueError("o título deve ter de 1 a 120 caracteres")
        if not MIN_TASKS <= len(self.tasks) <= most:
            raise ValueError(f"o plano deve ter de {MIN_TASKS} a {most} tarefas")
        known: set[str] = set()
        for number, task in enumerate(self.tasks, start=1):
            if task.key != f"T{number}":
                raise ValueError(f"a tarefa {number} deve ter key T{number}")
            if task.agent_code not in agents:
                raise ValueError(
                    f"{task.key}: {task.agent_code} não pode receber tarefas; "
                    f"use {', '.join(sorted(agents))}"
                )
            # Só depender de tarefas anteriores torna ciclos impossíveis.
            if invalid := set(task.depends_on) - known:
                raise ValueError(
                    f"{task.key} só pode depender de tarefas anteriores, e não de "
                    f"{', '.join(sorted(invalid))}"
                )
            if not 1 <= len(task.title.strip()) <= 120 or len(task.objective.strip()) < 10:
                raise ValueError(f"{task.key}: título de até 120 caracteres e objetivo claro")
            if not 1 <= len(task.acceptance_criteria) <= MAX_CRITERIA or not all(
                item.strip() for item in task.acceptance_criteria
            ):
                raise ValueError(f"{task.key}: use de 1 a {MAX_CRITERIA} critérios de aceite")
            known.add(task.key)
        if not any(task.required for task in self.tasks):
            raise ValueError("pelo menos uma tarefa precisa ser obrigatória")


class PlanReview(StrictModel):
    approved: bool
    summary: str
    changes: list[str]

    @property
    def status(self) -> Literal["completed"]:
        return "completed"


class CriterionCheck(StrictModel):
    number: int
    met: bool
    note: str


class TaskReview(StrictModel):
    """A aprovação é calculada pelos critérios; o revisor não a declara."""

    summary: str
    criteria: list[CriterionCheck]
    corrections: list[str]

    @property
    def status(self) -> Literal["completed"]:
        return "completed"

    @property
    def approved(self) -> bool:
        return all(item.met for item in self.criteria)


def plan_contract(agents: Collection[str], most: int = MAX_TASKS) -> Contract:
    def parse(text: str, _: set[str]) -> Plan:
        plan = Plan.model_validate_json(text)
        plan.check(agents, most)
        return plan

    return Contract(Plan.model_json_schema(), parse)


def _parse_plan_review(text: str, _: set[str]) -> PlanReview:
    review = PlanReview.model_validate_json(text)
    if not review.approved and not review.changes:
        raise ValueError("diga o que precisa mudar em changes")
    return review


PLAN_REVIEW = Contract(PlanReview.model_json_schema(), _parse_plan_review)


def review_contract(criteria: int) -> Contract:
    def parse(text: str, _: set[str]) -> TaskReview:
        review = TaskReview.model_validate_json(text)
        if [item.number for item in review.criteria] != list(range(1, criteria + 1)):
            raise ValueError(f"avalie os critérios de 1 a {criteria}, em ordem e sem repetir")
        if not review.approved and not review.corrections:
            raise ValueError("diga o que corrigir em corrections")
        return review

    return Contract(TaskReview.model_json_schema(), parse)


def _parse_report(text: str, sources: set[str]) -> AgentOutput:
    output = BRIEF.parse(text, sources)
    assert isinstance(output, AgentOutput)  # noqa: S101
    # As ações da missão já foram decididas; o relatório não abre pedidos novos.
    if any(action.type != "other" for action in output.proposed_actions):
        raise ValueError('no relatório, proposed_actions só aceita ações do tipo "other"')
    return output


REPORT = Contract(BRIEF.schema, _parse_report)
