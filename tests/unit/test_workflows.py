from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from backend.agents.definition import load_registry
from backend.missions.reports import Report, to_markdown
from backend.workflows.registry import MAX_ANSWER, WorkflowTemplate, load_workflows

WORKFLOWS = load_workflows()


def test_the_eight_workflows_only_use_defined_agents() -> None:
    assert set(WORKFLOWS) == {
        "market-intelligence",
        "financial-health",
        "competitor-intelligence",
        "lead-generation",
        "marketing-campaign",
        "supplier-evaluation",
        "recruitment",
        "corporate-audit",
    }
    registry = load_registry()
    for workflow in WORKFLOWS.values():
        assert set(workflow.team) <= set(registry)
        # Quem revisa as entregas não executa nenhuma: ninguém revisa o próprio trabalho.
        assert "EXEC-004" not in {task.agent for task in workflow.tasks}


@pytest.mark.parametrize("code", WORKFLOWS)
def test_actions_are_only_asked_from_who_can_propose_them(code: str) -> None:
    registry = load_registry()
    for task in WORKFLOWS[code].tasks:
        if "ação save_file" in task.objective:
            assert "save_file" in registry[task.agent].actions


def _data(**changes: Any) -> dict[str, Any]:
    return WORKFLOWS["recruitment"].model_dump() | changes


def _task(key: str, **changes: Any) -> dict[str, Any]:
    fields = {
        "key": key,
        "title": f"Tarefa {key}",
        "agent": "HR-001",
        "objective": "Fazer algo útil.",
        "criteria": ["Está feito."],
    }
    return fields | changes


@pytest.mark.parametrize(
    ("tasks", "message"),
    [
        ([_task("T1"), _task("T2")], "de 3 a 10 tarefas"),
        ([_task(f"T{n}") for n in range(1, 12)], "de 3 a 10 tarefas"),
        ([_task("T1", depends_on=["T2"]), _task("T2"), _task("T3")], "tarefas anteriores"),
        (
            [_task("T1", required=False), _task("T2", depends_on=["T1"]), _task("T3")],
            "depende de uma tarefa opcional",
        ),
    ],
)
def test_broken_templates_are_rejected(tasks: list[dict[str, Any]], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        WorkflowTemplate.model_validate(_data(tasks=tasks))


def test_answers_become_a_readable_objective() -> None:
    workflow = WORKFLOWS["market-intelligence"]
    answers = {"market": " Café\x00 em grãos ", "decision": "Lançar ou não"}
    text = workflow.compose(answers)
    assert "Mercado:\nCafé em grãos" in text and "O que você já sabe: não informado." in text
    assert workflow.title({"market": "x " * 200}).endswith("…")
    assert len(workflow.title({"market": "x" * 400})) <= 120
    for wrong, message in (
        ({"market": "Café"}, "preencha o campo Decisão"),
        (answers | {"admin": "sim"}, "campos desconhecidos"),
        (answers | {"known": "x" * (MAX_ANSWER + 1)}, "caracteres"),
    ):
        with pytest.raises(ValueError, match=message):
            workflow.compose(wrong)


def test_markdown_separates_evidence_and_neutralizes_markup() -> None:
    agent = SimpleNamespace(name="Report Generator", employee_code="AUD-004")
    from datetime import UTC, datetime

    mission = SimpleNamespace(
        id=uuid4(),
        title="Café",
        status="partial",
        objective="Avaliar",
        finished_at=datetime(2026, 12, 26, tzinfo=UTC),
    )
    result = {
        "summary": "Veja ![x](https://mau.example/p.png) <script>",
        "structured_result": {
            "findings": [
                {"kind": "fact", "statement": "Cresceu 3%", "sources": ["T1"]},
                {"kind": "hypothesis", "statement": "Pode crescer", "sources": []},
            ],
            "recommendations": [{"action": "Testar.", "rationale": "É barato."}],
        },
        "limitations": ["Só uma fonte."],
    }
    task = SimpleNamespace(key="T1", title="Mercado", status="completed", agent=agent)
    report = Report(mission, SimpleNamespace(agent=agent, result=result), True)  # type: ignore[arg-type]
    text = to_markdown(report, [task])  # type: ignore[list-item]
    assert report.count() == {"fact": 1, "inference": 0, "hypothesis": 1}
    assert "![x](" not in text and "<script>" not in text.replace("\\<script\\>", "")
    assert "- Cresceu 3% Fonte: T1 (Mercado)." in text
    assert text.index("## Fatos") < text.index("## Hipóteses") < text.index("## Limitações")
    assert "confidenciais" in text and "concluída em parte" in text
