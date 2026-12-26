import os
import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from apps.api.app import create_app
from backend.core.config import Settings, get_settings
from backend.core.database import build_engine, build_session_factory
from backend.identity.service import IdentityService
from scripts.local_services import LocalPostgres, free_port, start_redis_emulator

ORIGIN = "http://localhost:3000"


@dataclass(frozen=True)
class Account:
    email: str
    password: str


@pytest.fixture(scope="session")
def postgres_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """PostgreSQL real: o do CI quando informado, ou um cluster temporário."""
    if external := os.environ.get("NEXUS_TEST_DATABASE_URL"):
        yield external
        return
    server = LocalPostgres(tmp_path_factory.mktemp("pg"), free_port(), durable=False)
    server.start()
    yield server.url
    server.stop()


@pytest.fixture(scope="session")
def redis_url() -> Iterator[str]:
    if external := os.environ.get("NEXUS_TEST_REDIS_URL"):
        # Um banco lógico por processo do xdist: os testes usam flushdb.
        worker = os.environ.get("PYTEST_XDIST_WORKER", "gw0").removeprefix("gw")
        yield f"{external.rstrip('/')}/{worker}"
        return
    port = free_port()
    process = start_redis_emulator(port)
    yield f"redis://127.0.0.1:{port}/0"
    if process:
        process.kill()
        process.wait()


@contextmanager
def alembic_config(url: str) -> Iterator[Config]:
    """Aponta o Alembic para um banco específico, sem ler o .env de quem executa."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", url)
        patch.setenv("REDIS_URL", "redis://127.0.0.1:1/0")
        patch.setenv("APP_SECRET_KEY", secrets.token_urlsafe(48))
        get_settings.cache_clear()
        yield Config(str(Path(__file__).parents[1] / "alembic.ini"))
    get_settings.cache_clear()


@contextmanager
def _database(server_url: str, template: str = "template1") -> Iterator[str]:
    name = f"test_{uuid4().hex}"
    admin = make_url(server_url).set(drivername="postgresql", database="postgres")
    with psycopg.connect(admin.render_as_string(hide_password=False), autocommit=True) as server:
        server.execute(f"CREATE DATABASE {name} TEMPLATE {template}")
        yield make_url(server_url).set(database=name).render_as_string(hide_password=False)
        server.execute(f"DROP DATABASE {name} WITH (FORCE)")


@pytest.fixture
def empty_database(postgres_url: str) -> Iterator[str]:
    with _database(postgres_url) as url:
        yield url


@pytest.fixture(scope="session")
def migrated_template(postgres_url: str) -> Iterator[str]:
    """Migra uma vez; cada teste recebe uma cópia nova desse banco."""
    with _database(postgres_url) as url:
        with alembic_config(url) as config:
            command.upgrade(config, "head")
        yield str(make_url(url).database)


@pytest.fixture
def settings(
    postgres_url: str, migrated_template: str, redis_url: str, tmp_path: Path
) -> Iterator[Settings]:
    client = Redis.from_url(redis_url)
    client.flushdb()
    client.close()
    with _database(postgres_url, migrated_template) as url:
        yield Settings(
            _env_file=None,
            app_env="test",
            app_secret_key=secrets.token_urlsafe(48),
            frontend_url=ORIGIN,
            database_url=url,
            redis_url=redis_url,
            redis_emulated=False,
            ai_provider="anthropic",
            anthropic_api_key=None,
            ai_model="claude-sonnet-5-6",
            # Nenhum teste grava na pasta de exportação de verdade.
            export_dir=tmp_path / "exports",
            # Sem o modelo de busca, mesmo que ele esteja instalado neste computador.
            embedding_model_dir=tmp_path / "models",
        )


@pytest.fixture
def db_factory(settings: Settings) -> Iterator[sessionmaker[Session]]:
    engine = build_engine(settings)
    yield build_session_factory(engine)
    engine.dispose()


@pytest.fixture
def db(db_factory: sessionmaker[Session]) -> Iterator[Session]:
    with db_factory() as session:
        yield session


@pytest.fixture
def owner(db: Session, settings: Settings) -> Account:
    account = Account("owner@example.test", secrets.token_urlsafe(16))
    IdentityService(db, settings).create_owner(
        organization_name="Organização de teste",
        email=account.email,
        display_name="Pessoa Proprietária",
        password=account.password,
    )
    return account


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings), headers={"Origin": ORIGIN}) as test_client:
        yield test_client


@pytest.fixture
def login(client: TestClient) -> Callable[[Account], None]:
    def do_login(account: Account) -> None:
        response = client.post(
            "/api/v1/auth/login", json={"email": account.email, "password": account.password}
        )
        assert response.status_code == 200, response.text

    return do_login
