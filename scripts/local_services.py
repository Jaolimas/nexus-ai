"""PostgreSQL + pgvector reais e um emulador de Redis, para máquinas sem Docker.

Só para desenvolvimento e testes. Os dados ficam fora do projeto porque o OneDrive
corromperia um banco em uso ao tentar sincronizá-lo.
"""

import importlib.util
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

PG_PORT = 55432
REDIS_PORT = 56379
DATABASE = "nexus"
USER = "nexus"
# O pacote do PostgreSQL para Windows não traz esta biblioteca. Veja a decisão 0017.
WINDOWS_LIBRARIES = Path(__file__).resolve().parent / "windows" / "bin"


def local_dir() -> Path:
    return Path(os.environ.get("NEXUS_LOCAL_DIR") or Path.home() / ".nexus-ai")


def library_environment() -> dict[str, str]:
    if sys.platform != "win32":
        return dict(os.environ)
    return {**os.environ, "PATH": f"{WINDOWS_LIBRARIES}{os.pathsep}{os.environ.get('PATH', '')}"}


def is_listening(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def _windows_output(*command: str) -> str:
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW
    return subprocess.run(
        command,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        errors="replace",
        creationflags=flags,
        check=False,
    ).stdout


def port_owner(port: int) -> str | None:
    for line in _windows_output("netstat", "-ano", "-p", "TCP").splitlines():
        parts = line.split()
        # Endereço remoto com porta 0 é quem escuta; o nome do estado muda com o idioma do Windows.
        if len(parts) >= 5 and parts[1] == f"127.0.0.1:{port}" and parts[2].endswith(":0"):
            return parts[-1]
    return None


def postgres_family(pid: str) -> list[str]:
    """O servidor e os filhos dele. Um filho órfão mantém a porta ocupada em nome do pai morto."""
    query = (
        "Get-CimInstance Win32_Process -Filter \"Name='postgres.exe' and "
        f'(ProcessId={int(pid)} or ParentProcessId={int(pid)})" | ForEach-Object ProcessId'
    )
    return _windows_output("powershell", "-NoProfile", "-Command", query).split()


def free_port() -> int:
    """Uma porta livre, sorteada fora da faixa que o sistema distribui em sequência.

    Pedir a porta 0 dava o mesmo número a dois processos de teste abertos juntos: um usava o Redis
    do outro e falhava quando ele encerrava.
    """
    for _ in range(100):
        port = 20_000 + secrets.randbelow(10_000)
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise SystemExit("Não encontrei uma porta livre.")


class LocalPostgres:
    def __init__(self, root: Path, port: int, *, durable: bool = True) -> None:
        self._data = root / "postgres-18"
        self._password_file = root / "postgres-password"
        self._log = root / "postgres.log"
        self._root = root
        self._port = port
        self._durable = durable

    @property
    def url(self) -> str:
        password = self._password_file.read_text(encoding="ascii")
        return f"postgresql+psycopg://{USER}:{password}@127.0.0.1:{self._port}/{DATABASE}"

    @staticmethod
    def binary(name: str) -> str:
        spec = importlib.util.find_spec("pixeltable_pgserver")
        if spec is None or spec.origin is None:
            raise SystemExit("Falta o grupo de dependências 'local'. Rode `npm run setup`.")
        suffix = ".exe" if sys.platform == "win32" else ""
        return str(Path(spec.origin).parent / "pginstall18" / "bin" / f"{name}{suffix}")

    def _run(self, name: str, *args: str) -> int:
        # Sem pipes: o servidor herdaria os descritores e a leitura nunca terminaria.
        flags = 0
        if sys.platform == "win32":
            # Terminal próprio e invisível: fechar o de quem abriu derrubaria o banco pela metade.
            flags = subprocess.CREATE_NO_WINDOW
        return subprocess.run(
            [self.binary(name), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=library_environment(),
            creationflags=flags,
            check=False,
        ).returncode

    def _initialize(self) -> None:
        self._root.mkdir(parents=True, exist_ok=True)
        if not self._password_file.exists():
            self._password_file.write_text(secrets.token_urlsafe(24), encoding="ascii")
            self._password_file.chmod(0o600)
        if (self._data / "PG_VERSION").exists():
            return
        args = ["-D", str(self._data), "-U", USER, f"--pwfile={self._password_file}"]
        args += ["-A", "scram-sha-256", "-E", "UTF8", "--locale=C"]
        if not self._durable:
            args.append("--no-sync")
        if self._run("initdb", *args) != 0:
            raise SystemExit(f"Não foi possível criar o banco local em {self._data}")

    def start(self) -> None:
        self._initialize()
        data = str(self._data)
        if self._run("pg_ctl", "-D", data, "status") != 0:
            if is_listening(self._port):
                self._end_stuck_server()
            if is_listening(self._port):
                raise SystemExit(f"A porta {self._port} já está em uso por outro programa.")
            options = f"-p {self._port} -c listen_addresses=127.0.0.1"
            if not self._durable:
                options += " -c fsync=off -c synchronous_commit=off -c full_page_writes=off"
            started = self._run(
                "pg_ctl", "-D", data, "-l", str(self._log), "-o", options, "-w", "start"
            )
            if started != 0:
                raise SystemExit(f"O PostgreSQL local não iniciou. Veja {self._log}")
        self._ensure_database()

    def _end_stuck_server(self) -> None:
        """Encerra um PostgreSQL nosso que travou: segura a porta, mas não responde.

        Só age se quem ocupa a porta for o servidor registrado na nossa pasta de dados, e só sobre
        processos postgres.exe. O banco se recupera ao abrir, pelo registro de transações.
        """
        if sys.platform != "win32":
            return
        try:
            pid = (self._data / "postmaster.pid").read_text(encoding="utf-8").splitlines()[0]
        except (OSError, IndexError):
            return
        if not pid.isdigit() or port_owner(self._port) != pid:
            return
        for member in postgres_family(pid):
            _windows_output("taskkill", "/F", "/PID", member)
        deadline = time.monotonic() + 10
        while is_listening(self._port) and time.monotonic() < deadline:
            time.sleep(0.2)

    def _ensure_database(self) -> None:
        import psycopg

        admin_url = self.url.replace("+psycopg", "").rsplit("/", 1)[0] + "/postgres"
        with psycopg.connect(admin_url, autocommit=True) as connection:
            query = "SELECT 1 FROM pg_database WHERE datname = %s"
            if connection.execute(query, (DATABASE,)).fetchone() is None:
                connection.execute(f"CREATE DATABASE {DATABASE}")

    def stop(self) -> None:
        self._run("pg_ctl", "-D", str(self._data), "-m", "fast", "-w", "stop")


def start_redis_emulator(port: int) -> "subprocess.Popen[bytes] | None":
    if is_listening(port):
        return None
    process = subprocess.Popen(
        [sys.executable, "-m", "scripts.redis_emulator", str(port)], stdin=subprocess.DEVNULL
    )
    deadline = time.monotonic() + 20
    while not is_listening(port):
        if process.poll() is not None or time.monotonic() > deadline:
            process.kill()
            raise SystemExit("O emulador de Redis não iniciou.")
        time.sleep(0.1)
    return process
