"""O instalador do Windows e a abertura com dois cliques."""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import desktop, dev, local_services
from scripts.local_services import WINDOWS_LIBRARIES, LocalPostgres, library_environment

ROOT = Path(__file__).resolve().parents[2]
INSTALLER = ROOT / "Instalar-NEXUS.cmd"
LAUNCHER = ROOT / "scripts" / "windows" / "nexus.ps1"


def test_powershell_51_reads_the_accents() -> None:
    # Sem a marca, o PowerShell do Windows lê o arquivo com outra codificação.
    assert LAUNCHER.read_bytes().startswith(b"\xef\xbb\xbf")


def test_installer_calls_a_script_that_exists() -> None:
    text = INSTALLER.read_text(encoding="ascii")
    assert r"%~dp0scripts\windows\nexus.ps1" in text
    assert LAUNCHER.is_file()
    assert (LAUNCHER.parent / "nexus.ico").is_file()


def test_bundled_library_is_the_reviewed_one() -> None:
    library = WINDOWS_LIBRARIES / "libwinpthread-1.dll"
    assert (
        hashlib.sha256(library.read_bytes()).hexdigest()
        == "1bbd639c9be4bc7517beb0fac9ac13502d270e9bf07fcd223de8cc40d9c15408"
    )
    assert (WINDOWS_LIBRARIES / "libwinpthread-LICENSE.txt").is_file()


@pytest.mark.skipif(sys.platform != "win32", reason="só o pacote do Windows precisa dela")
def test_postgres_runs_on_a_windows_without_git(monkeypatch: pytest.MonkeyPatch) -> None:
    system = os.environ["SYSTEMROOT"]
    monkeypatch.setenv("PATH", f"{system}\\System32;{system}")
    command = [LocalPostgres.binary("postgres"), "--version"]
    done = subprocess.run(command, capture_output=True, env=library_environment(), check=False)
    assert done.returncode == 0
    assert b"PostgreSQL" in done.stdout


def test_error_shows_the_last_line_written_for_people(tmp_path: Path) -> None:
    log = tmp_path / "app.log"
    log.write_text(
        'Traceback\n\x1b[31mA porta 3000 já está em uso.\x1b[0m\n{"level": "info"}\n\n',
        encoding="utf-8",
    )
    assert desktop.last_message(log) == "A porta 3000 já está em uso."
    assert desktop.last_message(tmp_path / "missing.log") == ""


def test_only_one_app_opens_at_a_time() -> None:
    first = desktop.take_lock()
    if first is None:
        pytest.skip("A NEXUS está aberta neste computador.")
    try:
        assert desktop.take_lock() is None
    finally:
        first.close()


def test_app_window_uses_its_own_profile(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    commands: list[list[str]] = []
    monkeypatch.setenv("NEXUS_LOCAL_DIR", str(tmp_path))
    monkeypatch.setattr(desktop, "find_browser", lambda: "browser.exe")
    monkeypatch.setattr(subprocess, "Popen", lambda command, **_: commands.append(command))
    desktop.open_app_window(demo=True)
    assert f"--app={desktop.APP_URL}" in commands[0]
    assert f"--user-data-dir={tmp_path / 'window-demo'}" in commands[0]


def test_a_second_copy_reuses_the_key_of_the_same_data(tmp_path: Path) -> None:
    assert dev.shared_secret_key(tmp_path, "chave-atual") == "chave-atual"
    assert dev.shared_secret_key(tmp_path) == "chave-atual"


@pytest.mark.skipif(sys.platform != "win32", reason="usa os processos do Windows")
def test_only_ends_the_server_of_our_own_data(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    server = LocalPostgres(tmp_path, 1)
    (tmp_path / "postgres-18").mkdir()
    (tmp_path / "postgres-18" / "postmaster.pid").write_text("123\n", encoding="utf-8")
    ended: list[str] = []
    monkeypatch.setattr(local_services, "postgres_family", lambda _pid: ["456"])
    monkeypatch.setattr(local_services, "_windows_output", lambda *args: ended.append(args[-1]))
    monkeypatch.setattr(local_services, "port_owner", lambda _port: "999")
    server._end_stuck_server()
    assert ended == []
    monkeypatch.setattr(local_services, "port_owner", lambda _port: "123")
    server._end_stuck_server()
    assert ended == ["456"]
