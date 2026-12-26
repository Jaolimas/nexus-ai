"""Inicia a NEXUS AI localmente: serviços, migrations, API e interface.

Se o .env aponta para as portas do modo sem Docker, inicia PostgreSQL e Redis locais.
Caso contrário, usa o que o .env indicar (por exemplo, o docker-compose.yml).
Com --demo, abre a empresa fictícia em um banco separado, só para leitura e sem IA.
Com --desktop, quem abriu é o aplicativo: pede a primeira conta em uma janela e encerra quando a
entrada se fecha.
"""

import os
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from scripts.local_services import (
    PG_PORT,
    REDIS_PORT,
    LocalPostgres,
    is_listening,
    local_dir,
    start_redis_emulator,
)

if TYPE_CHECKING:
    from backend.core.config import Settings

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
API_PORT = 8000
WEB_PORT = 3000
DEMO_PG_PORT = 55433
DEMO_REDIS_PORT = 56380
# A demonstração não usa nenhuma delas; vazias, também não chegam ao processo.
CREDENTIALS = (
    "ANTHROPIC_API_KEY",
    "NEWS_API_KEY",
    "ALPHA_VANTAGE_API_KEY",
    "DADOS_ABERTOS_API_KEY",
    "SEC_CONTACT_EMAIL",
    "MESSAGE_WEBHOOK_URL",
    "SMTP_HOST",
    "SMTP_USERNAME",
    "SMTP_PASSWORD",
    "SMTP_FROM",
    "LANGFUSE_PROJECT_ID",
    "LANGFUSE_SECRET_KEY",
)


def shared_secret_key(folder: Path, current: str | None = None) -> str:
    """A chave fica junto dos dados: outra cópia do programa precisa da mesma para lê-los."""
    key_file = folder / "secret-key"
    if not key_file.exists():
        key_file.write_text(current or secrets.token_urlsafe(48), encoding="ascii")
        key_file.chmod(0o600)
    return key_file.read_text(encoding="ascii")


def write_env(postgres: LocalPostgres, secret_key: str) -> None:
    ENV_FILE.write_text(
        "# Gerado por `npm run dev` para uso local sem Docker. Não commite.\n"
        "APP_ENV=development\n"
        f"APP_SECRET_KEY={secret_key}\n"
        f"FRONTEND_URL=http://localhost:{WEB_PORT}\n"
        f"API_BASE_URL=http://127.0.0.1:{API_PORT}\n"
        f"DATABASE_URL={postgres.url}\n"
        f"REDIS_URL=redis://127.0.0.1:{REDIS_PORT}/0\n"
        "REDIS_EMULATED=true\n"
        "\n# claude_code usa o seu login do Claude; anthropic usa uma chave da API.\n"
        "AI_PROVIDER=claude_code\n"
        "ANTHROPIC_API_KEY=\n"
        "AI_MODEL=claude-opus-5-6\n"
        "# Limite de gasto com IA em 24 horas, em dólares.\n"
        "AI_BUDGET_24H_USD=2.00\n",
        encoding="utf-8",
    )
    print("Criei um .env local com segredos aleatórios.", flush=True)


def stop_tree(process: "subprocess.Popen[bytes]") -> None:
    if process.poll() is not None:
        return
    if sys.platform == "win32":
        # terminate() deixaria órfãos os processos filhos do Next.
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(process.pid)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        # Um processo preso não pode impedir que os outros, e o banco, sejam encerrados.
        process.kill()


def use_demo(postgres: LocalPostgres, folder: Path) -> None:
    """Outro banco, outra chave e nenhuma credencial do .env: nada se mistura com os seus dados."""
    os.environ.update(
        APP_ENV="development",
        DEMO_MODE="true",
        APP_SECRET_KEY=shared_secret_key(folder),
        DATABASE_URL=postgres.url,
        MIGRATION_DATABASE_URL=" ",
        REDIS_URL=f"redis://127.0.0.1:{DEMO_REDIS_PORT}/0",
        REDIS_EMULATED="true",
        FRONTEND_URL=f"http://localhost:{WEB_PORT}",
        API_BASE_URL=f"http://127.0.0.1:{API_PORT}",
        EXECUTION_MODE="inline",
        **dict.fromkeys(CREDENTIALS, " "),
    )


def has_account(settings: "Settings") -> bool:
    from sqlalchemy import select

    from backend.core.database import build_engine
    from backend.identity.models import User

    engine = build_engine(settings)
    try:
        with engine.connect() as connection:
            return connection.execute(select(User.id).limit(1)).first() is not None
    finally:
        engine.dispose()


def ask_for_account(stop: threading.Event) -> bool:
    """Abre a janela da primeira conta. Falso se a pessoa desistir."""
    form = subprocess.Popen(
        [sys.executable, "-m", "scripts.first_account"], stdin=subprocess.DEVNULL
    )
    while form.poll() is None:
        if stop.wait(0.2):
            stop_tree(form)
    if form.returncode not in (0, 3):
        raise SystemExit("A janela para criar a conta não abriu.")
    return form.returncode == 0


def stop_when_input_closes(stop: threading.Event) -> None:
    def watch() -> None:
        # Direto do sistema: a leitura do Python prenderia a entrada e quebraria a saída normal.
        while os.read(0, 1):
            pass
        stop.set()

    threading.Thread(target=watch, daemon=True).start()


def run_step(*module: str) -> None:
    command = [sys.executable, "-m", *module]
    if subprocess.run(command, stdin=subprocess.DEVNULL, check=False).returncode != 0:
        raise SystemExit(f"A preparação do banco falhou em: {' '.join(module)}")


def main(argv: list[str] | None = None) -> int:
    from backend.core.config import get_settings

    options = sys.argv[1:] if argv is None else argv
    demo, desktop = "--demo" in options, "--desktop" in options
    stop = threading.Event()
    if desktop:
        stop_when_input_closes(stop)
    os.chdir(ROOT)
    for port in (API_PORT, WEB_PORT):
        if is_listening(port):
            print(f"A porta {port} já está em uso. A NEXUS já está aberta?", file=sys.stderr)
            return 1

    folder = local_dir() / "demo" if demo else local_dir()
    postgres = LocalPostgres(folder, DEMO_PG_PORT if demo else PG_PORT)
    postgres_started = False
    processes: list[subprocess.Popen[bytes]] = []
    try:
        if demo:
            postgres_started = True
            postgres.start()
            use_demo(postgres, folder)
        elif not ENV_FILE.exists():
            postgres_started = True
            postgres.start()
            write_env(postgres, shared_secret_key(folder))
        settings = get_settings()
        if not demo and urlsplit(settings.database_url.get_secret_value()).port == PG_PORT:
            postgres_started = True
            postgres.start()
            shared_secret_key(folder, settings.app_secret_key.get_secret_value())
        redis_port = urlsplit(settings.redis_url.get_secret_value()).port
        if redis_port in (REDIS_PORT, DEMO_REDIS_PORT):
            emulator = start_redis_emulator(redis_port)
            if emulator:
                processes.append(emulator)

        run_step("alembic", "upgrade", "head")
        run_step("backend.cli", "sync-catalog")
        if demo:
            run_step("backend.cli", "seed-demo")
        elif desktop and not has_account(settings) and not ask_for_account(stop):
            return 0

        api = [sys.executable, "-m", "uvicorn", "apps.api.main:app"]
        api += ["--host", "127.0.0.1", "--port", str(API_PORT)]
        # Conexões de acompanhamento ficam abertas; não esperar por elas ao encerrar.
        api += ["--timeout-graceful-shutdown", "3"]
        processes.append(subprocess.Popen(api, stdin=subprocess.DEVNULL))
        # O site consulta a API ao abrir: antes dela, mostraria a tela errada.
        while not is_listening(API_PORT) and processes[-1].poll() is None and not stop.is_set():
            time.sleep(0.2)
        web_dir = ROOT / "apps" / "web"
        next_bin = ROOT / "node_modules" / "next" / "dist" / "bin" / "next"
        web = ["node", str(next_bin), "dev", "--hostname", "127.0.0.1", "--port", str(WEB_PORT)]
        processes.append(subprocess.Popen(web, cwd=web_dir, stdin=subprocess.DEVNULL))
        print(f"\nNEXUS AI: http://localhost:{WEB_PORT}  (Ctrl+C para parar)\n", flush=True)
        while all(process.poll() is None for process in processes):
            if stop.wait(0.5):
                return 0
        print("Um dos processos parou. Encerrando os demais.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        for process in reversed(processes):
            stop_tree(process)
        if postgres_started:
            postgres.stop()


if __name__ == "__main__":
    raise SystemExit(main())
