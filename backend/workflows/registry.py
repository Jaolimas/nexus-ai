"""Workflows prontos: missões com o plano já escrito e testado.

Um modelo fixa quem faz o quê e o que é uma boa entrega. A execução é a mesma de qualquer missão,
com aprovação do plano, revisão, limites e auditoria. Mudar o conteúdo exige aumentar a versão.
"""

from functools import lru_cache
from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.missions.contracts import MAX_WORKFLOW_TASKS, Plan, PlannedTask
from backend.missions.roles import REVIEWERS

_TEMPLATES = Path(__file__).parent / "templates"
MAX_ANSWER = 6000
MAX_OBJECTIVE = 12_000


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class WorkflowInput(_Section):
    id: str
    label: str
    hint: str
    example: str | None = None
    required: bool = True
    long: bool = False


class WorkflowTask(_Section):
    key: str
    title: str
    agent: str
    objective: str
    criteria: list[str]
    depends_on: list[str] = []
    required: bool = True


class WorkflowTemplate(_Section):
    code: str
    version: int = Field(ge=1)
    name: str
    purpose: str
    deliverable: str
    # Primeira frase do objetivo da missão; as respostas da pessoa vêm depois.
    goal: str
    # Quem escreve o relatório final.
    reporter: str
    # Um cuidado que a pessoa precisa ler antes de preencher.
    notice: str | None = None
    inputs: list[WorkflowInput] = Field(min_length=1)
    tasks: list[WorkflowTask]

    @model_validator(mode="after")
    def check_plan(self) -> Self:
        self.plan("Demonstração").check({task.agent for task in self.tasks}, MAX_WORKFLOW_TASKS)
        by_key = {task.key: task for task in self.tasks}
        for task in self.tasks:
            # Uma tarefa opcional que falha não pode derrubar uma obrigatória.
            if task.required and not all(by_key[key].required for key in task.depends_on):
                raise ValueError(f"{self.code}: {task.key} depende de uma tarefa opcional")
        if len({item.id for item in self.inputs}) != len(self.inputs):
            raise ValueError(f"{self.code}: há campos repetidos")
        return self

    @property
    def team(self) -> list[str]:
        """Quem precisa estar em atividade: executores, relator e quem revisa as entregas."""
        codes = [*(task.agent for task in self.tasks), self.reporter, REVIEWERS[0]]
        return list(dict.fromkeys(codes))

    def compose(self, answers: dict[str, str]) -> str:
        """O objetivo da missão, em texto que a pessoa e os agentes leem do mesmo jeito."""
        if unknown := set(answers) - {item.id for item in self.inputs}:
            raise ValueError(f"campos desconhecidos: {', '.join(sorted(unknown))}")
        parts = [self.goal]
        for item in self.inputs:
            answer = answers.get(item.id, "").replace("\x00", "").strip()
            if item.required and len(answer) < 3:
                raise ValueError(f"preencha o campo {item.label}")
            if len(answer) > MAX_ANSWER:
                raise ValueError(f"{item.label}: use até {MAX_ANSWER} caracteres")
            if answer:
                parts.append(f"{item.label}:\n{answer}")
            else:
                parts.append(f"{item.label}: não informado.")
        text = "\n\n".join(parts)
        if len(text) > MAX_OBJECTIVE:
            raise ValueError("o texto está longo demais; envie os dados como um documento da base")
        return text

    def title(self, answers: dict[str, str]) -> str:
        subject = " ".join(answers.get(self.inputs[0].id, "").split())
        title = f"{self.name}: {subject}"
        return title if len(title) <= 120 else f"{title[:115].rsplit(' ', 1)[0]}…"

    def plan(self, title: str) -> Plan:
        return Plan(
            status="completed",
            title=title,
            summary=f"{self.purpose} O plano segue o workflow {self.name}, versão {self.version}.",
            tasks=[
                PlannedTask(
                    key=task.key,
                    title=task.title,
                    objective=task.objective,
                    agent_code=task.agent,
                    depends_on=task.depends_on,
                    acceptance_criteria=task.criteria,
                    required=task.required,
                )
                for task in self.tasks
            ],
            limitations=[],
        )


@lru_cache
def load_workflows() -> dict[str, WorkflowTemplate]:
    found = [
        WorkflowTemplate.model_validate(yaml.safe_load(path.read_text("utf-8")))
        for path in sorted(_TEMPLATES.glob("*.yaml"))
    ]
    workflows = {item.code: item for item in sorted(found, key=lambda item: item.name)}
    if len(workflows) != len(found):
        raise ValueError("há workflows com o mesmo código")
    return workflows
