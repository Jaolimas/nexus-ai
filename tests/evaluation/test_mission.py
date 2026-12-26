"""Uma missão inteira com o Claude de verdade. Consome o limite do plano ou créditos.

Só roda quando pedida: NEXUS_EVALUATE_MISSION=<arquivo do relatório> pytest -n0 tests/evaluation
NEXUS_EVALUATE_USD limita o gasto equivalente. O plano é aprovado pelo próprio teste.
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

REPORT = os.environ.get("NEXUS_EVALUATE_MISSION")
BUDGET = os.environ.get("NEXUS_EVALUATE_USD", "1.00")
pytestmark = pytest.mark.skipif(not REPORT, reason="avaliação com modelo real, só sob pedido")

OBJECTIVE = (
    "Tenho US$ 40 por mês para gastar com IA pelos próximos 6 meses e quero lançar um blog da "
    "empresa. Decida se faço isso agora e como, sem estourar esse valor. Use poucas tarefas."
)


def _wait(client: TestClient, mission_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        mission: dict[str, Any] = client.get(f"/api/v1/missions/{mission_id}").json()
        if mission["status"] not in ("planning", "running"):
            return mission
        time.sleep(1)
    raise AssertionError("a missão não parou")


def test_mission_with_the_real_model(settings: Settings, owner: Account) -> None:
    real = get_settings()
    chosen = {
        name: getattr(real, name)
        for name in ("ai_provider", "claude_code_path", "anthropic_api_key", "ai_model")
    }
    app = create_app(settings.model_copy(update=chosen | {"ai_budget_24h_usd": Decimal(BUDGET)}))
    with TestClient(app, headers={"Origin": ORIGIN}) as client:
        credentials = {"email": owner.email, "password": owner.password}
        assert client.post("/api/v1/auth/login", json=credentials).status_code == 200
        for number in range(1, 5):
            path = f"/api/v1/agents/EXEC-00{number}/status"
            assert client.put(path, json={"status": "active"}).status_code == 200
        body = {"objective": OBJECTIVE, "budget_usd": BUDGET}
        mission = _wait(client, client.post("/api/v1/missions", json=body).json()["id"])
        if mission["status"] == "awaiting_approval":
            path = f"/api/v1/missions/{mission['id']}/plan-decision"
            decision = {"action": "approve", "plan_version": mission["plan_version"]}
            assert client.post(path, json=decision).status_code == 202
            mission = _wait(client, mission["id"])
        runs = [
            client.get(f"/api/v1/agent-runs/{delivery['run_id']}").json()
            for task in mission["tasks"]
            for delivery in task["deliveries"]
        ]
        usage = client.get("/api/v1/analytics/usage?days=1").json()
    report = {"model": real.ai_model, "mission": mission, "runs": runs, "usage": usage}
    Path(str(REPORT)).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    assert mission["status"] in ("completed", "partial"), mission["message"]
