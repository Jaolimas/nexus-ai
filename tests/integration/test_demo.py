"""A demonstração: dados fictícios identificados, banco separado, só leitura e nenhuma IA."""

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from apps.api.app import create_app
from backend.agents.models import LlmUsage
from backend.core.config import Settings
from backend.core.errors import AppError
from backend.demo.seed import DATA, seed_demo
from backend.identity.models import Organization
from tests.conftest import ORIGIN, Account


@pytest.fixture
def demo(settings: Settings, db_factory: sessionmaker[Session]) -> Settings:
    chosen = settings.model_copy(update={"demo_mode": True})
    assert seed_demo(db_factory, chosen)
    return chosen


def test_every_screen_opens_with_the_seeded_company(demo: Settings) -> None:
    with TestClient(create_app(demo), headers={"Origin": ORIGIN}) as client:
        assert client.get("/api/v1/auth/options").json() == {"demo": True}
        opened = client.post("/api/v1/auth/demo")
        assert opened.status_code == 200
        assert client.get("/api/v1/auth/me").json()["demo"] is True

        def read(path: str) -> object:
            response = client.get(f"/api/v1{path}")
            assert response.status_code == 200, (path, response.text)
            return response.json()

        missions = client.get("/api/v1/missions").json()["items"]
        assert sorted(item["status"] for item in missions) == ["completed", "interrupted"]
        for item in missions:
            detail = client.get(f"/api/v1/missions/{item['id']}").json()
            assert detail["tasks"] and detail["events"]
            assert client.get(f"/api/v1/missions/{item['id']}/trace").json()["spans"]
        done = next(item for item in missions if item["status"] == "completed")
        assert all(
            task["deliveries"][0]["review"]["approved"]
            for task in client.get(f"/api/v1/missions/{done['id']}").json()["tasks"]
        )
        read(f"/reports/{done['id']}")
        runs = client.get("/api/v1/agent-runs?limit=100").json()
        assert len(runs) == 8
        for run in runs:
            read(f"/agent-runs/{run['id']}")
            read(f"/agent-runs/{run['id']}/trace")
        for path in (
            "/dashboard",
            "/reports",
            "/documents",
            "/memories",
            "/approvals",
            "/analytics/performance?days=30",
            "/analytics/usage?days=30",
            "/audit-logs",
            "/integrations",
            "/skills",
            "/workflows",
            "/system/status",
        ):
            read(path)
        assert client.get("/api/v1/approvals/count").json() == {"pending": 1}
        saving = next(
            item
            for item in client.get("/api/v1/approvals").json()["policies"]
            if item["action_type"] == "save_file"
        )
        assert saving["route"] == "pasta da demonstração"
        # Nada muda, nem o que está esperando uma decisão.
        waiting = client.get("/api/v1/approvals").json()["pending"][0]
        refused = client.post(f"/api/v1/approvals/{waiting['id']}/reject", json={})
        assert refused.json()["error"]["code"] == "demo_read_only"


def test_costs_match_the_measured_evaluations(demo: Settings, db: Session) -> None:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    runs = [*data["runs"], *(run for mission in data["missions"] for run in mission["runs"])]
    total = db.scalar(select(func.sum(LlmUsage.estimated_cost)))
    assert float(total or 0) == pytest.approx(sum(float(run["usage"]["cost"]) for run in runs))


def test_no_day_goes_over_the_daily_budget(demo: Settings, db: Session) -> None:
    day = func.date(LlmUsage.created_at)
    per_day = db.scalars(select(func.sum(LlmUsage.estimated_cost)).group_by(day)).all()
    assert len(per_day) > 5
    assert max(per_day) <= demo.ai_budget_24h_usd


def test_seeding_twice_changes_nothing(
    demo: Settings, db_factory: sessionmaker[Session], db: Session
) -> None:
    assert not seed_demo(db_factory, demo)
    assert db.scalar(select(func.count()).select_from(Organization)) == 1


def test_a_real_company_is_never_touched(
    settings: Settings, owner: Account, db_factory: sessionmaker[Session]
) -> None:
    with pytest.raises(AppError, match="DEMO_MODE"):
        seed_demo(db_factory, settings)
    with pytest.raises(AppError, match="organização real"):
        seed_demo(db_factory, settings.model_copy(update={"demo_mode": True}))


def test_the_demo_file_has_no_personal_data() -> None:
    content = DATA.read_text(encoding="utf-8").lower()
    for word in ("jvl", "c:\\\\users", "@gmail", "pytest", "sk-ant"):
        assert word not in content
