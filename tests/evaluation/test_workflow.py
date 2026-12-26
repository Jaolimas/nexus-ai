"""Um workflow inteiro e duas tarefas avulsas com o Claude de verdade. Consome o limite do plano.

Só roda quando pedida: NEXUS_EVALUATE_WORKFLOW=<arquivo do relatório> pytest -n0 tests/evaluation
NEXUS_EVALUATE_USD limita o gasto equivalente do workflow. O plano é aprovado pelo próprio teste.
"""

import json
import os
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from apps.api.app import create_app
from backend.core.config import Settings, get_settings
from tests.conftest import ORIGIN, Account
from tests.evaluation.test_mission import _wait

REPORT = os.environ.get("NEXUS_EVALUATE_WORKFLOW")
BUDGET = os.environ.get("NEXUS_EVALUATE_USD", "1.50")
pytestmark = pytest.mark.skipif(not REPORT, reason="avaliação com modelo real, só sob pedido")

# Currículos fictícios, escritos para este teste.
ANSWERS = {
    "role": "Atendimento a clientes por chat, período integral, remoto.",
    "essentials": "Escrever com clareza e já ter atendido clientes.",
    "resumes": (
        "Pessoa A: 3 anos de atendimento por chat em loja virtual, média de 40 conversas por "
        "dia. Escreveu a central de ajuda.\n\n"
        "Pessoa B: 1 ano de recepção em clínica. Curso de redação. 52 anos, mãe de dois filhos."
    ),
}
SINGLE = {
    "TECH-004": "Quais falhas críticas do PostgreSQL foram publicadas nos últimos 120 dias e o "
    "que devo conferir primeiro? Uso PostgreSQL 18.",
    "MKT-002": "Leia https://example.com/ e diga o que a página oferece. Compare com a nossa "
    "assinatura de café de R$ 59 por mês.",
}


def _finish(client: TestClient, run_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 400
    while time.monotonic() < deadline:
        run: dict[str, Any] = client.get(f"/api/v1/agent-runs/{run_id}").json()
        if run["status"] != "running":
            return run
        time.sleep(1)
    raise AssertionError("a tarefa não terminou")


def test_workflow_with_the_real_model(settings: Settings, owner: Account) -> None:
    real = get_settings()
    chosen = {
        name: getattr(real, name)
        for name in ("ai_provider", "claude_code_path", "anthropic_api_key", "ai_model")
    }
    app = create_app(settings.model_copy(update=chosen | {"ai_budget_24h_usd": Decimal(2)}))
    with TestClient(app, headers={"Origin": ORIGIN}) as client:
        credentials = {"email": owner.email, "password": owner.password}
        assert client.post("/api/v1/auth/login", json=credentials).status_code == 200
        started = []
        for code, objective in SINGLE.items():
            client.put(f"/api/v1/agents/{code}/status", json={"status": "active"})
            created = client.post(f"/api/v1/agents/{code}/runs", json={"objective": objective})
            started.append(created.json()["id"])
        single = [_finish(client, run_id) for run_id in started]
        assert client.post("/api/v1/workflows/recruitment/team").status_code == 204
        created = client.post(
            "/api/v1/workflows/recruitment/runs", json={"answers": ANSWERS, "budget_usd": BUDGET}
        )
        mission = _wait(client, created.json()["id"])
        decision = {"action": "approve", "plan_version": mission["plan_version"]}
        path = f"/api/v1/missions/{mission['id']}"
        assert client.post(f"{path}/plan-decision", json=decision).status_code == 202
        mission = _wait(client, mission["id"])
        runs = [
            client.get(f"/api/v1/agent-runs/{delivery['run_id']}").json()
            for task in mission["tasks"]
            for delivery in task["deliveries"]
        ]
        markdown = client.get(f"/api/v1/reports/{mission['id']}/markdown").text
        usage = client.get("/api/v1/analytics/usage?days=1").json()
    report = {
        "model": real.ai_model,
        "single": single,
        "mission": mission,
        "runs": runs,
        "markdown": markdown,
        "usage": usage,
    }
    Path(str(REPORT)).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    assert mission["status"] in ("completed", "partial"), mission["message"]
