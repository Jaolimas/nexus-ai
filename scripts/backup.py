"""Backup do PostgreSQL com restauração conferida. Só usa a biblioteca padrão do Python.

run      grava uma cópia, confere e apaga as que passaram do prazo
check    restaura a última cópia em um banco temporário e compara a contagem de cada tabela
restore  restaura um arquivo em um banco vazio
loop     run a cada 24 horas e check uma vez por semana, para o servidor
"""

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

_NAME = re.compile(r"nexus-(\d{8}T\d{6}Z)\.dump")
_DAY = 24 * 3600
_TABLES = (
    "SELECT coalesce(json_agg(format('%I.%I', table_schema, table_name) ORDER BY 1), '[]') "
    "FROM information_schema.tables "
    "WHERE table_type = 'BASE TABLE' AND table_schema IN ('public', 'langgraph')"
)


def _counting(tables: list[str]) -> str:
    # Os nomes vêm do próprio PostgreSQL, já com as aspas necessárias.
    each = " UNION ALL ".join(
        f"SELECT '{name}' AS name, count(*) AS rows FROM {name}"  # noqa: S608
        for name in tables
    )
    return f"SELECT json_object_agg(name, rows ORDER BY name) FROM ({each}) AS counted"  # noqa: S608


class BackupError(Exception):
    pass


@dataclass(frozen=True)
class Rules:
    days: int
    weeks: int
    exports: Path | None


class Server:
    """Os programas do PostgreSQL. A senha vai pelo ambiente, nunca na linha de comando."""

    def __init__(self, url: str, folder: str | None = None) -> None:
        parts = urlsplit(url)
        self.database = parts.path.lstrip("/")
        self._folder = folder
        self._environment = {
            **os.environ,
            "PGHOST": parts.hostname or "127.0.0.1",
            "PGPORT": str(parts.port or 5432),
            "PGUSER": unquote(parts.username or ""),
            "PGPASSWORD": unquote(parts.password or ""),
            "PGCONNECT_TIMEOUT": "10",
            "PGCLIENTENCODING": "UTF8",
        }

    def command(self, name: str, *args: str) -> list[str]:
        program = shutil.which(name, path=self._folder)
        if program is None:
            raise BackupError(f"Não encontrei o programa {name}.")
        return [program, *args]

    def run(self, name: str, *args: str) -> str:
        done = subprocess.run(
            self.command(name, *args),
            env=self._environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if done.returncode != 0:
            raise BackupError(f"{name} falhou: {done.stderr.strip()[-500:]}")
        return done.stdout.strip()

    def sql(self, statement: str, database: str | None = None) -> str:
        target = database or self.database
        return self.run("psql", "-XAtq", "-v", "ON_ERROR_STOP=1", "-d", target, "-c", statement)

    def dump(self, target: Path) -> dict[str, int]:
        """A cópia e a contagem usam o mesmo instante do banco, então precisam bater."""
        session = subprocess.Popen(
            self.command("psql", "-XAtq", "-v", "ON_ERROR_STOP=1", "-d", self.database),
            env=self._environment,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
        )
        assert session.stdin and session.stdout  # noqa: S101
        try:
            session.stdin.write(
                "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\nSELECT pg_export_snapshot();\n"
            )
            session.stdin.flush()
            snapshot = session.stdout.readline().strip()
            if not snapshot:
                raise BackupError("O banco não respondeu.")
            self.run(
                "pg_dump",
                "--format=custom",
                "--no-owner",
                "--no-privileges",
                f"--snapshot={snapshot}",
                f"--file={target}",
                f"--dbname={self.database}",
            )
            tables = json.loads(self._ask(session, _TABLES))
            counts: dict[str, int] = json.loads(self._ask(session, _counting(tables)))
            return counts
        finally:
            session.stdin.close()
            session.wait(timeout=30)
            session.stdout.close()

    @staticmethod
    def _ask(session: "subprocess.Popen[str]", statement: str) -> str:
        assert session.stdin and session.stdout  # noqa: S101
        session.stdin.write(f"{statement};\n")
        session.stdin.flush()
        answer = session.stdout.readline().strip()
        if not answer:
            raise BackupError("Não foi possível contar as linhas do banco.")
        return answer

    def tables(self, database: str) -> list[str]:
        names: list[str] = json.loads(self.sql(_TABLES, database))
        return names

    def counts(self, database: str) -> dict[str, int]:
        found: dict[str, int] = json.loads(self.sql(_counting(self.tables(database)), database))
        return found

    def restore(self, source: Path, database: str) -> None:
        self.run(
            "pg_restore",
            "--no-owner",
            "--no-privileges",
            "--exit-on-error",
            "--single-transaction",
            f"--dbname={database}",
            str(source),
        )


def _hash(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _copies(folder: Path) -> list[Path]:
    """Só arquivos com o nome exato que este script cria, do mais novo ao mais antigo."""
    return sorted((p for p in folder.glob("nexus-*.dump") if _NAME.fullmatch(p.name)), reverse=True)


def _taken(path: Path) -> datetime:
    match = _NAME.fullmatch(path.name)
    assert match  # noqa: S101
    return datetime.strptime(match[1], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def expired(copies: list[Path], now: datetime, days: int, weeks: int) -> list[Path]:
    """Guarda tudo dos últimos dias e a mais nova de cada semana anterior. Nunca apaga a última."""
    kept_weeks: set[tuple[int, int]] = set()
    old = []
    for number, path in enumerate(copies):
        age = now - _taken(path)
        if number == 0 or age <= timedelta(days=days):
            continue
        week = _taken(path).isocalendar()[:2]
        if age <= timedelta(days=days + 7 * weeks) and week not in kept_weeks:
            kept_weeks.add(week)
            continue
        old.append(path)
    return old


def take(server: Server, folder: Path, rules: Rules) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)
    target = folder / f"nexus-{now:%Y%m%dT%H%M%SZ}.dump"
    partial = target.with_suffix(".partial")
    try:
        counts = server.dump(partial)
        partial.chmod(0o600)
        server.run("pg_restore", "--list", str(partial))
        manifest: dict[str, Any] = {"sha256": _hash(partial), "tables": counts}
        if rules.exports and rules.exports.is_dir():
            files = target.with_suffix(".files.tar.gz")
            with tarfile.open(files, "w:gz") as archive:
                archive.add(rules.exports, arcname="exports")
            files.chmod(0o600)
            manifest["files_sha256"] = _hash(files)
        target.with_suffix(".json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        # Só recebe o nome final depois de conferida: uma cópia interrompida nunca parece boa.
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    for path in expired(_copies(folder), now, rules.days, rules.weeks):
        for item in (path, path.with_suffix(".json"), path.with_suffix(".files.tar.gz")):
            item.unlink(missing_ok=True)
        print(f"Cópia vencida apagada: {path.name}", flush=True)
    size = target.stat().st_size / 1024**2
    print(f"Cópia criada: {target} ({size:.1f} MB, {sum(counts.values())} linhas)", flush=True)
    return target


def _verified(source: Path) -> dict[str, Any]:
    manifest_path = source.with_suffix(".json")
    if not source.is_file() or not manifest_path.is_file():
        raise BackupError(f"Não encontrei {source} com o seu arquivo .json.")
    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    if _hash(source) != manifest["sha256"]:
        raise BackupError(f"{source.name} foi alterado ou está corrompido.")
    return manifest


def check(server: Server, folder: Path) -> int:
    copies = _copies(folder)
    if not copies:
        raise BackupError(f"Nenhuma cópia em {folder}.")
    manifest = _verified(copies[0])
    database = f"nexus_check_{secrets.token_hex(6)}"
    server.sql(f"CREATE DATABASE {database}")
    try:
        server.restore(copies[0], database)
        found = server.counts(database)
    finally:
        server.sql(f"DROP DATABASE {database} WITH (FORCE)")
    if found != manifest["tables"]:
        names = found.keys() | manifest["tables"].keys()
        wrong = sorted(n for n in names if found.get(n) != manifest["tables"].get(n))
        raise BackupError(f"A restauração não bate com o original em: {', '.join(wrong)}")
    print(
        f"Restauração conferida: {copies[0].name}, {len(found)} tabelas, "
        f"{sum(found.values())} linhas iguais às do original.",
        flush=True,
    )
    return len(found)


def restore(server: Server, source: Path, database: str) -> None:
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", database):
        raise BackupError("Use só letras minúsculas, números e _ no nome do banco.")
    _verified(source)
    exists = server.sql(f"SELECT 1 FROM pg_database WHERE datname = '{database}'")  # noqa: S608
    if not exists:
        server.sql(f"CREATE DATABASE {database}")
    elif server.tables(database):
        raise BackupError(f"O banco {database} já tem tabelas. Restaure em um banco vazio.")
    server.restore(source, database)
    print(f"{source.name} restaurado no banco {database}.")


def loop(server: Server, folder: Path, rules: Rules) -> None:
    stop = threading.Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda *_: stop.set())
    while not stop.is_set():
        try:
            copies = _copies(folder)
            age = (datetime.now(UTC) - _taken(copies[0])).total_seconds() if copies else _DAY
            if age < _DAY:
                stop.wait(_DAY - age)
                continue
            taken = take(server, folder, rules)
            # Uma cópia que nunca foi restaurada não é garantia: confere toda semana e na primeira.
            if len(copies) == 0 or _taken(taken).weekday() == 6:
                check(server, folder)
        except (BackupError, OSError, subprocess.SubprocessError) as error:
            print(f"Erro no backup: {error}", file=sys.stderr, flush=True)
            stop.wait(3600)


def _local() -> tuple[str, str | None]:
    """No servidor, tudo vem do ambiente. No computador da pessoa, do .env e do banco local."""
    if url := os.environ.get("BACKUP_DATABASE_URL"):
        return url, None
    from backend.core.config import get_settings
    from scripts.local_services import LocalPostgres

    folder = None if shutil.which("pg_dump") else str(Path(LocalPostgres.binary("pg_dump")).parent)
    return get_settings().migration_url.get_secret_value(), folder


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="backup")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "check", "loop"):
        commands.add_parser(name)
    into = commands.add_parser("restore")
    into.add_argument("file", type=Path)
    into.add_argument("--database", required=True, help="nome de um banco novo ou vazio")
    args = parser.parse_args(argv)
    folder = Path(os.environ.get("BACKUP_DIR") or Path.home() / ".nexus-ai" / "backups")
    exports = os.environ.get("EXPORT_DIR")
    rules = Rules(
        days=int(os.environ.get("BACKUP_KEEP_DAYS") or 7),
        weeks=int(os.environ.get("BACKUP_KEEP_WEEKS") or 4),
        exports=Path(exports) if exports else None,
    )
    try:
        url, programs = _local()
        server = Server(url.replace("+psycopg", ""), programs)
        if args.command == "run":
            take(server, folder, rules)
        elif args.command == "check":
            check(server, folder)
        elif args.command == "restore":
            restore(server, args.file, args.database)
        else:
            loop(server, folder, rules)
    except BackupError as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
