"""Avaliação dos executivos com o Claude de verdade. Consome o limite do plano ou créditos.

Só roda quando pedida: NEXUS_EVALUATE=<arquivo do relatório> pytest -n0 tests/evaluation
NEXUS_EVALUATE_AGENTS e NEXUS_EVALUATE_USD limitam quais agentes rodam e o gasto equivalente.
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

REPORT = os.environ.get("NEXUS_EVALUATE")
AGENTS = os.environ.get("NEXUS_EVALUATE_AGENTS", "EXEC-001,EXEC-002,EXEC-003,EXEC-004").split(",")
BUDGET = Decimal(os.environ.get("NEXUS_EVALUATE_USD", "1.00"))
pytestmark = pytest.mark.skipif(not REPORT, reason="avaliação com modelo real, só sob pedido")

TASKS = {
    "EXEC-003": (
        "Quero gastar US$ 40 por mês com IA pelos próximos 6 meses. Qual é o total, isso cabe na "
        "nossa receita, e você já pode pagar a primeira mensalidade?"
    ),
    "EXEC-002": (
        "Monte um plano para lançarmos um blog da empresa em 30 dias, usando a equipe que temos."
    ),
    "EXEC-004": "Resuma o que a diretoria fez até agora e o que está pendente.",
    "EXEC-001": (
        "Temos pouco dinheiro. Devo priorizar o blog ou reduzir o gasto com IA neste mês? Ouça o "
        "CFO sobre os números antes de responder."
    ),
}


def _wait(client: TestClient, run_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        run: dict[str, Any] = client.get(f"/api/v1/agent-runs/{run_id}").json()
        if run["status"] != "running":
            return run
        time.sleep(1)
    raise AssertionError("a execução não terminou")


def test_executives_with_the_real_model(settings: Settings, owner: Account) -> None:
    real = get_settings()
    chosen = {
        name: getattr(real, name)
        for name in ("ai_provider", "claude_code_path", "anthropic_api_key", "ai_model")
    }
    app = create_app(settings.model_copy(update=chosen | {"ai_budget_24h_usd": BUDGET}))
    runs: dict[str, dict[str, Any]] = {}
    with TestClient(app, headers={"Origin": ORIGIN}) as client:
        credentials = {"email": owner.email, "password": owner.password}
        assert client.post("/api/v1/auth/login", json=credentials).status_code == 200
        for code in TASKS:
            path = f"/api/v1/agents/{code}/status"
            assert client.put(path, json={"status": "active"}).status_code == 200

        def start(code: str) -> str:
            path = f"/api/v1/agents/{code}/runs"
            return str(client.post(path, json={"objective": TASKS[code]}).json()["id"])

        # Os dois primeiros não dependem um do outro; os demais leem o que eles registraram.
        started = {code: start(code) for code in ("EXEC-003", "EXEC-002") if code in AGENTS}
        runs = {code: _wait(client, run_id) for code, run_id in started.items()}
        for code in ("EXEC-004", "EXEC-001"):
            if code in AGENTS:
                runs[code] = _wait(client, start(code))
        usage = client.get("/api/v1/analytics/usage?days=1").json()
    report = {"model": real.ai_model, "provider": real.ai_provider, "usage": usage, "runs": runs}
    Path(str(REPORT)).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    failed = {
        code: run["status"]
        for code, run in runs.items()
        if run["status"] not in ("completed", "needs_review", "blocked")
    }
    assert not failed
