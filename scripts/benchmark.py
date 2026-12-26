"""Mede as telas com um banco grande e sintético, em um PostgreSQL temporário.

`python -m scripts.benchmark` cria o banco, mede e apaga tudo. Nada toca no banco da NEXUS nem
chama a IA. O tempo inclui a API inteira (sessão, permissão, consultas e JSON), sem a rede.
"""

import argparse
import json
import logging
import secrets
import statistics
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Connection, create_engine, event, text

from apps.api.app import create_app
from backend.core.config import Settings, get_settings
from backend.core.database import build_session_factory
from backend.identity.service import IdentityService
from scripts.local_services import LocalPostgres, free_port, start_redis_emulator

ORIGIN = "http://localhost:3000"
VOLUME = {"missions": 3000, "runs": 30000, "steps": 90000, "calls": 90000, "audit": 200000}

# Um ano de uso, com os mesmos formatos que a aplicação grava. Os textos são sintéticos.
SEED = """
CREATE TEMP TABLE ref AS SELECT
  (SELECT id FROM organizations) AS org, (SELECT id FROM users) AS usr,
  (SELECT array_agg(id ORDER BY employee_code) FROM agents) AS agents;

INSERT INTO missions (organization_id, created_by, title, objective, status, budget_usd,
  plan_version, plan, created_at, finished_at)
SELECT org, usr, 'Missão sintética ' || n, 'Objetivo sintético ' || n, 'completed', 2, 1,
  '{"title": "x", "summary": "x", "limitations": []}', at, at + interval '3 minutes'
FROM ref, generate_series(1, :missions) n,
  LATERAL (SELECT now() - interval '365 days' * n / :missions AS at) t;

CREATE TEMP TABLE m AS SELECT id, created_at, row_number() OVER (ORDER BY id) AS n FROM missions;
CREATE INDEX ON m (n);

INSERT INTO mission_tasks (mission_id, agent_id, plan_version, key, position, title, description,
  acceptance_criteria, required, status, completed_at)
SELECT m.id, agents[1 + (m.n + k) % 47], 1, 'T' || k, k, 'Tarefa ' || k, 'x', '["a", "b"]',
  true, 'completed', m.created_at
FROM ref, m, generate_series(1, 4) k;

INSERT INTO agent_runs (id, organization_id, agent_id, requested_by, root_run_id, mission_id,
  purpose, status, objective, result, provider, model, definition_version, instructions_hash,
  deadline_at, created_at, finished_at)
SELECT r.id, org, agents[1 + i % 47], usr, r.id, m.id,
  CASE WHEN m.id IS NULL THEN 'direct' WHEN i % 10 = 1 THEN 'report' ELSE 'task' END,
  CASE WHEN i % 20 = 0 THEN 'failed' ELSE 'completed' END, 'Tarefa sintética ' || i,
  jsonb_build_object('summary', repeat('Texto sintético. ', 30), 'confidence', 0.8,
    'limitations', '[]'::jsonb, 'proposed_actions', '[]'::jsonb, 'structured_result',
    jsonb_build_object('recommendations', '[]'::jsonb, 'findings', (
      SELECT jsonb_agg(jsonb_build_object('statement', repeat('Achado ', 20), 'kind', 'fact',
        'sources', '["pedido"]'::jsonb)) FROM generate_series(1, 5)))),
  'synthetic', 'claude-opus-5-6', 1, 'x', at, at, at + interval '40 seconds'
FROM ref, generate_series(1, :runs) i
LEFT JOIN m ON i % 5 > 0 AND m.n = 1 + (i / 10) % :missions,
  LATERAL (SELECT gen_random_uuid() AS id,
    coalesce(m.created_at, now() - interval '365 days' * i / :runs) AS at) r;

CREATE TEMP TABLE r AS SELECT id, agent_id, created_at, row_number() OVER (ORDER BY id) AS n
FROM agent_runs;
CREATE INDEX ON r (n);

INSERT INTO agent_run_steps (run_id, position, tool, skill_version, arguments, result, status,
  duration_ms, created_at)
SELECT r.id, 1 + (i - 1) / :runs, (ARRAY['calculator', 'business_diagnosis', 'ibge_indicator'])
    [1 + i % 3], CASE WHEN i % 3 = 1 THEN 1 END, '{}', 
  jsonb_build_object('text', repeat('dado ', 100)),
  CASE WHEN i % 25 = 0 THEN 'error' ELSE 'ok' END, 120, r.created_at
FROM generate_series(1, :steps) i JOIN r ON r.n = 1 + (i - 1) % :runs;

INSERT INTO llm_usage (organization_id, run_id, agent_id, provider, model, input_tokens,
  output_tokens, cached_tokens, cache_write_tokens, reasoning_tokens, estimated_cost, latency_ms,
  status, created_at)
SELECT org, r.id, r.agent_id, 'synthetic', 'claude-opus-5-6', 900, 400, 0, 0, 0, 0.012,
  4000 + i % 9000, 'ok', r.created_at
FROM ref, generate_series(1, :calls) i JOIN r ON r.n = 1 + (i - 1) % :runs;

INSERT INTO audit_logs (organization_id, actor_type, actor_id, event_type, entity_type, entity_id,
  details, correlation_id, created_at)
SELECT org, 'user', usr, (ARRAY['agent.run_started', 'agent.run_finished', 'mission.created'])
  [1 + i % 3], 'agent_run', r.id, '{}', gen_random_uuid(), now() - interval '365 days' * i / :audit
FROM ref, generate_series(1, :audit) i JOIN r ON r.n = 1 + i % :runs;

INSERT INTO approval_requests (organization_id, agent_id, run_id, position, action_type,
  description, reason, payload, payload_hash, risk, risk_reasons, status, expires_at, decided_by,
  decided_at, finished_at, created_at)
SELECT org, r.agent_id, r.id, 1, 'save_file', 'Ação sintética', 'x',
  '{"destination": "a.md", "subject": "x", "content": "x", "route": "x"}', repeat('0', 64), 'low',
  '["x"]', CASE WHEN i % 3 = 0 THEN 'rejected' ELSE 'executed' END, r.created_at, usr,
  r.created_at, r.created_at, r.created_at
FROM ref, generate_series(1, 3000) i JOIN r ON r.n = i;

INSERT INTO integration_calls (organization_id, connector, status, created_at)
SELECT org, (ARRAY['ibge', 'bcb', 'world_bank'])[1 + n % 3],
  CASE WHEN n % 4 = 0 THEN 'cache' ELSE 'ok' END, now() - interval '365 days' * n / :calls
FROM ref, generate_series(1, :calls) n;

INSERT INTO documents (organization_id, uploaded_by, title, source, file_name, media_type,
  content_hash, classification)
SELECT org, usr, 'Documento ' || n, 'sintético', n || '.txt', 'text', md5(n::text), 'internal'
FROM ref, generate_series(1, 300) n;
INSERT INTO document_chunks (document_id, position, content)
SELECT d.id, k, 'Trecho ' || k || ' sobre ' || (ARRAY['estoque', 'vendas', 'férias', 'contrato'])
  [1 + k % 4] || ' ' || repeat(md5(d.id::text || k) || ' ', 20)
FROM documents d, generate_series(1, 40) k;
"""


def seed(connection: Connection) -> None:
    for statement in SEED.split(";\n"):
        if statement.strip():
            names = {name: size for name, size in VOLUME.items() if f":{name}" in statement}
            connection.execute(text(statement), names)


def percentile(values: list[float], share: float) -> float:
    return sorted(values)[min(int(len(values) * share), len(values) - 1)]


def measure(client: TestClient, engine: Any, rounds: int) -> list[dict[str, Any]]:
    queries: Counter[str] = Counter()
    spent: Counter[str] = Counter()

    @event.listens_for(engine, "before_cursor_execute")
    def before(conn: Any, _cursor: Any, _statement: str, *_: Any) -> None:
        conn.info["started"] = time.perf_counter()

    @event.listens_for(engine, "after_cursor_execute")
    def after(conn: Any, _cursor: Any, statement: str, *_: Any) -> None:
        queries[statement] += 1
        spent[statement] += int((time.perf_counter() - conn.info["started"]) * 1_000_000)

    mission = client.get("/api/v1/missions?limit=1").json()["items"][0]["id"]
    run = client.get("/api/v1/agent-runs?limit=1").json()[0]["id"]
    paths = [
        "/dashboard",
        "/departments",
        "/agents",
        "/agents/EXEC-001/workspace",
        "/agent-runs",
        f"/agent-runs/{run}",
        f"/agent-runs/{run}/trace",
        "/missions",
        f"/missions/{mission}",
        f"/missions/{mission}/trace",
        "/workflows",
        "/reports",
        f"/reports/{mission}",
        "/approvals",
        "/approvals/count",
        "/skills",
        "/integrations",
        "/documents",
        "/memories",
        "/analytics/performance?days=30",
        "/analytics/performance?days=90",
        "/analytics/usage?days=30",
        "/audit-logs?limit=50",
        "/audit-logs?limit=50&event_type=mission.created",
        "/system/status",
        "search",
    ]
    results = []
    for path in paths:
        queries.clear()
        spent.clear()
        times = []
        for number in range(rounds + 1):
            started = time.perf_counter()
            if path == "search":
                response = client.post(
                    "/api/v1/documents/search", json={"query": "contrato de férias"}
                )
            else:
                response = client.get(f"/api/v1{path}")
            elapsed = (time.perf_counter() - started) * 1000
            if response.status_code != 200:
                raise SystemExit(f"{path} respondeu {response.status_code}: {response.text[:300]}")
            if number:  # A primeira só aquece as conexões.
                times.append(elapsed)
        slowest, cost = spent.most_common(1)[0] if spent else ("", 0)
        results.append(
            {
                "path": path.replace(mission, "{id}").replace(run, "{id}"),
                "p50_ms": round(statistics.median(times), 1),
                "p95_ms": round(percentile(times, 0.95), 1),
                "queries": round(sum(queries.values()) / (rounds + 1), 1),
                "kilobytes": round(len(response.content) / 1024, 1),
                "slowest_ms": round(cost / 1000 / (rounds + 1), 1),
                "slowest": " ".join(slowest.split())[:400],
            }
        )
    return results


def together(client: TestClient, people: int, each: int) -> dict[str, float]:
    """Várias pessoas pedindo o dashboard ao mesmo tempo, a tela mais aberta."""

    def one(_: int) -> float:
        started = time.perf_counter()
        client.get("/api/v1/dashboard").raise_for_status()
        return (time.perf_counter() - started) * 1000

    started = time.perf_counter()
    with ThreadPoolExecutor(people) as pool:
        times = list(pool.map(one, range(people * each)))
    total = time.perf_counter() - started
    return {
        "people": people,
        "requests_per_second": round(len(times) / total, 1),
        "p50_ms": round(statistics.median(times), 1),
        "p95_ms": round(percentile(times, 0.95), 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=15)
    parser.add_argument("--json", type=Path, help="grava também os números neste arquivo")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        postgres = LocalPostgres(Path(folder), free_port(), durable=False)
        redis_port = free_port()
        redis = start_redis_emulator(redis_port)
        postgres.start()
        try:
            settings = Settings(
                _env_file=None,
                app_env="test",
                app_secret_key=secrets.token_urlsafe(48),
                frontend_url=ORIGIN,
                database_url=postgres.url,
                redis_url=f"redis://127.0.0.1:{redis_port}/0",
                ai_provider="anthropic",
                # Sem worker aberto: nada muda no banco durante a medição.
                execution_mode="worker",
                embedding_model_dir=Path(folder) / "models",
            )
            run(settings, args.rounds, args.json)
        finally:
            postgres.stop()
            if redis:
                redis.kill()
                redis.wait()
    return 0


def run(settings: Settings, rounds: int, output: Path | None) -> None:
    get_settings.cache_clear()
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    import os

    os.environ["DATABASE_URL"] = settings.database_url.get_secret_value()
    os.environ["APP_SECRET_KEY"] = settings.app_secret_key.get_secret_value()
    os.environ["REDIS_URL"] = settings.redis_url.get_secret_value()
    os.environ["MIGRATION_DATABASE_URL"] = ""
    command.upgrade(config, "head")
    engine = create_engine(settings.database_url.get_secret_value())
    password = secrets.token_urlsafe(16)
    with build_session_factory(engine)() as db:
        IdentityService(db, settings).create_owner(
            organization_name="Medição",
            email="medicao@example.test",
            display_name="Medição",
            password=password,
        )
    started = time.perf_counter()
    with engine.begin() as connection:
        seed(connection)
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text("VACUUM ANALYZE"))
        size = connection.scalar(
            text("SELECT pg_size_pretty(pg_database_size(current_database()))")
        )
    engine.dispose()
    print(f"Banco sintético de {size}, criado em {time.perf_counter() - started:.0f} s: {VOLUME}")
    app = create_app(settings)
    logging.disable(logging.INFO)
    with TestClient(app, headers={"Origin": ORIGIN}) as client:
        body = {"email": "medicao@example.test", "password": password}
        client.post("/api/v1/auth/login", json=body).raise_for_status()
        rows = measure(client, app.state.engine, rounds)
        crowd = together(client, 8, 10)
    print(f"{'tela':<52}{'p50 ms':>8}{'p95 ms':>8}{'SQL':>6}{'KB':>8}{'pior SQL':>10}")
    for row in rows:
        print(
            f"{row['path']:<52}{row['p50_ms']:>8}{row['p95_ms']:>8}{row['queries']:>6}"
            f"{row['kilobytes']:>8}{row['slowest_ms']:>10}"
        )
    print(f"Dashboard com {crowd['people']} pedidos simultâneos: {crowd}")
    for row in sorted(rows, key=lambda item: -item["slowest_ms"])[:6]:
        print(f"\n{row['path']} {row['slowest_ms']} ms: {row['slowest']}")
    if output:
        report = {"volume": VOLUME, "size": size, "pages": rows, "together": crowd}
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
