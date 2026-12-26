"""A NEXUS como aplicativo do Windows: janela própria, sem terminal.

Os serviços rodam escondidos, em `scripts.dev --desktop`. Fechar a janela encerra todos: o processo
de lá percebe porque a entrada dele se fecha, mesmo se este aqui cair.
"""

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.dev import API_PORT, ROOT, WEB_PORT
from scripts.local_services import local_dir

if TYPE_CHECKING:
    import tkinter as tk

LOCK_PORT = 55431
APP_URL = f"http://localhost:{WEB_PORT}"
ICON = ROOT / "scripts" / "windows" / "nexus.ico"
BROWSERS = ("msedge.exe", "chrome.exe", "brave.exe")
# Com uma janela do mesmo perfil já aberta, o navegador só repassa o pedido e sai na hora.
HANDED_OVER_SECONDS = 5
STOP_SECONDS = 30
WORKING = (
    "Os agentes ainda estão trabalhando. Se fechar agora, esse trabalho para.\n\nFechar assim?"
)

CANVAS, INK, MUTED, ACCENT, DANGER = "#f5f5f7", "#1d1d1f", "#66666b", "#b04d29", "#c4232c"


def sharpen_text() -> None:
    """Sem isto, o Windows amplia a janela como imagem e o texto fica borrado."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)


def new_window(title: str) -> "tk.Tk":
    import tkinter as tk

    sharpen_text()
    root = tk.Tk()
    root.title(title)
    root.configure(background=CANVAS, padx=36, pady=28)
    root.resizable(False, False)
    if sys.platform == "win32":
        root.iconbitmap(default=str(ICON))  # type: ignore[no-untyped-call]
    return root


def center(root: "tk.Tk") -> None:
    root.update_idletasks()
    left = (root.winfo_screenwidth() - root.winfo_reqwidth()) // 2
    top = (root.winfo_screenheight() - root.winfo_reqheight()) // 3
    root.geometry(f"+{left}+{top}")
    root.lift()


def open_kind() -> str | None:
    """O que já responde neste computador: "company", "demo" ou nada."""
    try:
        url = f"http://127.0.0.1:{API_PORT}/api/v1/auth/options"
        with urllib.request.urlopen(url, timeout=3) as response:
            return "demo" if json.load(response).get("demo") else "company"
    except (OSError, ValueError, AttributeError):
        return None


def site_ready() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{WEB_PORT}/login", timeout=60) as response:
            return bool(response.status == 200)
    except OSError:
        return False


def find_browser() -> str | None:
    if sys.platform == "win32":
        import winreg

        for name in BROWSERS:
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                key = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{name}"
                try:
                    path = winreg.QueryValue(hive, key).strip('"')
                except OSError:
                    continue
                if Path(path).is_file():
                    return path
    return None


def open_app_window(demo: bool) -> "subprocess.Popen[bytes] | None":
    """Uma janela sem abas nem endereço, com perfil próprio: não toca no navegador da pessoa."""
    browser = find_browser()
    if browser is None:
        return None
    profile = local_dir() / ("window-demo" if demo else "window")
    return subprocess.Popen(
        [
            browser,
            f"--app={APP_URL}",
            f"--user-data-dir={profile}",
            "--window-size=1360,900",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-mode",
            "--disable-sync",
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def take_lock() -> socket.socket | None:
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        lock.close()
        return None
    return lock


def start_services(demo: bool, log: Path) -> "subprocess.Popen[bytes]":
    log.parent.mkdir(parents=True, exist_ok=True)
    command = [str(Path(sys.executable).with_name("python.exe")), "-m", "scripts.dev", "--desktop"]
    if demo:
        command.append("--demo")
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW
    with log.open("wb") as output:
        return subprocess.Popen(
            command,
            cwd=ROOT,
            stdin=subprocess.PIPE,
            stdout=output,
            stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "NEXUS_DESKTOP": "1"},
            creationflags=flags,
        )


def stop_services(services: "subprocess.Popen[bytes]") -> None:
    if services.stdin:
        services.stdin.close()
    try:
        services.wait(timeout=STOP_SECONDS)
    except subprocess.TimeoutExpired:
        from scripts.dev import stop_tree

        stop_tree(services)


def last_message(log: Path) -> str:
    """A última linha escrita para pessoas. As outras são registros em JSON ou cores do terminal."""
    try:
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    clean = (re.sub(r"\x1b\[[0-9;]*m", "", line).strip() for line in reversed(lines))
    return next((line for line in clean if line and not line.startswith("{")), "")[:300]


def agents_working() -> bool:
    from sqlalchemy import select
    from sqlalchemy.exc import SQLAlchemyError

    from backend.agents.models import AgentRun
    from backend.core.config import get_settings
    from backend.core.database import build_engine

    engine = build_engine(get_settings())
    try:
        with engine.connect() as connection:
            query = select(AgentRun.id).where(AgentRun.status == "running").limit(1)
            return connection.execute(query).first() is not None
    except SQLAlchemyError:
        return False
    finally:
        engine.dispose()


class App:
    def __init__(self, root: "tk.Tk", demo: bool) -> None:
        import tkinter as tk
        from tkinter import ttk

        self.root = root
        self.demo = demo
        self.log = local_dir() / ("app-demo.log" if demo else "app.log")
        self.error = ""
        self.ready = threading.Event()
        self.window: subprocess.Popen[bytes] | None = None
        self.opened_at = 0.0
        self.services = start_services(demo, self.log)

        name = "NEXUS AI, demonstração" if demo else "NEXUS AI"
        title = tk.Label(root, text=name, font=("Segoe UI Semibold", 18), bg=CANVAS, fg=INK)
        title.pack(anchor="w")
        self.status = tk.Label(
            root, text="Abrindo. Na primeira vez, demora um pouco mais.", font=("Segoe UI", 11)
        )
        self.status.configure(background=CANVAS, foreground=MUTED, justify="left", wraplength=420)
        self.status.pack(anchor="w", pady=(6, 18))
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(
            "Nexus.Horizontal.TProgressbar",
            background=ACCENT,
            troughcolor="#dcdce1",
            bordercolor=CANVAS,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            thickness=6,
        )
        self.progress = ttk.Progressbar(
            root, mode="indeterminate", length=420, style="Nexus.Horizontal.TProgressbar"
        )
        self.progress.pack()
        self.progress.start(12)
        self.actions = tk.Frame(root, bg=CANVAS)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        center(root)
        threading.Thread(target=self._wait_until_ready, daemon=True).start()
        root.after(200, self._watch_opening)

    def quit(self) -> None:
        self.root.destroy()

    def _wait_until_ready(self) -> None:
        while self.services.poll() is None:
            if site_ready():
                self.ready.set()
                return
            time.sleep(0.4)

    def _watch_opening(self) -> None:
        code = self.services.poll()
        if code is not None:
            if code:
                self.error = last_message(self.log) or "Os serviços não abriram."
            self.quit()
        elif self.ready.is_set():
            self._show()
        else:
            self.root.after(200, self._watch_opening)

    def _show(self) -> None:
        self.window = open_app_window(self.demo)
        self.opened_at = time.monotonic()
        if self.window is None:
            self._show_controls()
        else:
            self.root.withdraw()
        self.root.after(500, self._watch_open)

    def _watch_open(self) -> None:
        if self.services.poll() is not None:
            self.error = last_message(self.log) or "Os serviços pararam."
            self.quit()
            return
        if self.window is not None and self.window.poll() is not None:
            self.window = None
            if time.monotonic() - self.opened_at < HANDED_OVER_SECONDS:
                self._show_controls()
            elif self._may_close():
                self.quit()
                return
            else:
                self._show()
                return
        self.root.after(500, self._watch_open)

    def _may_close(self) -> bool:
        from tkinter import messagebox

        if self.demo or not agents_working():
            return True
        return messagebox.askyesno("NEXUS AI", WORKING, icon="warning", default="no")

    def _show_controls(self) -> None:
        """Sem Edge nem Chrome, a NEXUS usa o navegador padrão e esta janela serve para encerrar."""
        import tkinter as tk
        import webbrowser

        self.progress.pack_forget()
        self.status.configure(text="A NEXUS está aberta no navegador. Feche esta janela ao sair.")
        if not self.actions.winfo_children():
            for text, command in (
                ("Abrir a NEXUS", lambda: webbrowser.open(APP_URL)),
                ("Encerrar", lambda: self.quit() if self._may_close() else None),
            ):
                button = tk.Button(self.actions, text=text, command=command, font=("Segoe UI", 11))
                button.pack(side="left", padx=(0, 10))
            self.actions.pack(anchor="w")
        self.root.deiconify()
        center(self.root)
        if find_browser() is None:
            webbrowser.open(APP_URL)


def show_error(message: str) -> None:
    from tkinter import messagebox

    root = new_window("NEXUS AI")
    root.withdraw()
    messagebox.showerror("NEXUS AI", message, parent=root)
    root.destroy()


def main(argv: list[str] | None = None) -> int:
    demo = "--demo" in (sys.argv[1:] if argv is None else argv)
    wanted = "demo" if demo else "company"
    deadline = time.monotonic() + 15
    while True:
        running = open_kind()
        lock = take_lock()
        if running is None and lock:
            break
        if running == wanted:
            # Aberta por outro clique ou pelo terminal: só mostra a janela.
            open_app_window(demo)
            return 0
        if lock:
            lock.close()
        if time.monotonic() > deadline:
            other = "A outra versão da NEXUS está aberta. Feche a janela dela e tente de novo."
            show_error(other if running else "A NEXUS já está abrindo ou fechando. Aguarde.")
            return 1
        time.sleep(0.5)

    root = new_window("NEXUS AI")
    app = App(root, demo)
    try:
        root.mainloop()
    finally:
        stop_services(app.services)
        lock.close()
    if app.error:
        show_error(f"A NEXUS não abriu.\n\n{app.error}\n\nOs detalhes estão em {app.log}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
