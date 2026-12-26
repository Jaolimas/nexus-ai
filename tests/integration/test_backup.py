"""Backup de verdade: pg_dump e pg_restore contra o PostgreSQL dos testes."""

import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from sqlalchemy.engine import make_url

from backend.core.config import Settings
from scripts import backup
from scripts.local_services import LocalPostgres
from tests.conftest import Account


@pytest.fixture
def server(settings: Settings, owner: Account) -> backup.Server:
    folder = None if shutil.which("pg_dump") else str(Path(LocalPostgres.binary("psql")).parent)
    url = settings.database_url.get_secret_value().replace("+psycopg", "")
    return backup.Server(url, folder)


def _take(server: backup.Server, folder: Path, exports: Path | None = None) -> Path:
    return backup.take(server, folder, backup.Rules(days=7, weeks=4, exports=exports))


def _databases(settings: Settings) -> set[str]:
    url = make_url(settings.database_url.get_secret_value()).set(drivername="postgresql")
    with psycopg.connect(url.render_as_string(hide_password=False)) as connection:
        return {row[0] for row in connection.execute("SELECT datname FROM pg_database")}


def test_a_copy_restores_with_every_row(
    server: backup.Server,
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    exports = tmp_path / "exports"
    exports.mkdir()
    (exports / "relatorio.md").write_text("conteúdo", encoding="utf-8")
    copy = _take(server, tmp_path / "copies", exports)
    manifest = json.loads(copy.with_suffix(".json").read_text(encoding="utf-8"))
    assert manifest["tables"]["public.users"] == 1
    assert manifest["tables"]["public.agents"] == 47
    assert copy.with_suffix(".files.tar.gz").is_file()

    # Outros testes criam e apagam bancos ao mesmo tempo, então confere só o desta restauração.
    restored: list[str] = []
    counts = server.counts

    def spy(database: str) -> dict[str, int]:
        assert database in _databases(settings)
        restored.append(database)
        return counts(database)

    monkeypatch.setattr(server, "counts", spy)
    assert backup.check(server, copy.parent) == len(manifest["tables"])
    assert len(restored) == 1
    assert restored[0] not in _databases(settings)


def test_a_changed_copy_is_refused(server: backup.Server, tmp_path: Path) -> None:
    copy = _take(server, tmp_path)
    with copy.open("ab") as file:
        file.write(b"x")
    with pytest.raises(backup.BackupError, match="corrompido"):
        backup.check(server, tmp_path)


def test_a_restore_with_missing_rows_is_noticed(server: backup.Server, tmp_path: Path) -> None:
    copy = _take(server, tmp_path)
    path = copy.with_suffix(".json")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["tables"]["public.agents"] += 1
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(backup.BackupError, match=r"public\.agents"):
        backup.check(server, tmp_path)


def test_restore_never_overwrites_a_database(server: backup.Server, tmp_path: Path) -> None:
    copy = _take(server, tmp_path)
    with pytest.raises(backup.BackupError, match="já tem tabelas"):
        backup.restore(server, copy, server.database)
    with pytest.raises(backup.BackupError, match="minúsculas"):
        backup.restore(server, copy, 'x"; DROP DATABASE nexus')


def test_an_interrupted_copy_leaves_nothing_behind(
    server: backup.Server, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(target: Path) -> dict[str, int]:
        target.write_bytes(b"metade")
        raise backup.BackupError("caiu")

    monkeypatch.setattr(server, "dump", fail)
    with pytest.raises(backup.BackupError):
        _take(server, tmp_path)
    assert list(tmp_path.glob("nexus-*")) == []


def test_old_copies_are_thinned_to_one_a_week(tmp_path: Path) -> None:
    now = datetime(2026, 12, 26, 12, tzinfo=UTC)
    copies = [tmp_path / f"nexus-{now - timedelta(days=n):%Y%m%dT%H%M%SZ}.dump" for n in range(60)]
    kept = [p for p in copies if p not in backup.expired(copies, now, 7, 4)]
    assert kept[:8] == copies[:8]
    assert 4 <= len(kept[8:]) <= 5
    # Com o backup parado há meses, a última cópia continua guardada.
    assert backup.expired(copies[40:41], now, 7, 4) == []
