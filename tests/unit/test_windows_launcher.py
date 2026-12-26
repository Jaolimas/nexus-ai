"""O instalador do Windows e a abertura com dois cliques."""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import dev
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


def test_first_account_can_be_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    codes = iter([1, 0])
    calls: list[list[str]] = []

    def run(command: list[str], *, check: bool) -> "subprocess.CompletedProcess[bytes]":
        calls.append(command)
        return subprocess.CompletedProcess(command, next(codes))

    monkeypatch.setattr(subprocess, "run", run)
    dev.create_first_account()
    assert len(calls) == 2
    assert calls[0][-1] == "create-owner"


def test_first_account_gives_up_instead_of_looping(monkeypatch: pytest.MonkeyPatch) -> None:
    def run(command: list[str], *, check: bool) -> "subprocess.CompletedProcess[bytes]":
        return subprocess.CompletedProcess(command, 1)

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(SystemExit, match="A conta não foi criada"):
        dev.create_first_account()
