"""A janela que cria a primeira conta. Faz o mesmo que `create-owner`, sem terminal."""

import tkinter as tk

from backend.core.config import get_settings
from backend.core.database import build_engine, build_session_factory
from backend.core.errors import AppError
from backend.identity.service import IdentityService
from scripts.desktop import ACCENT, CANVAS, DANGER, INK, MUTED, center, new_window

CREATED, CANCELLED = 0, 3


def problem(name: str, email: str, password: str, repeated: str) -> str | None:
    if not name.strip():
        return "Informe o seu nome."
    if not email.strip():
        return "Informe o seu e-mail."
    if password != repeated:
        return "As senhas não são iguais."
    return None


def create(name: str, email: str, password: str) -> None:
    engine = build_engine(get_settings())
    try:
        with build_session_factory(engine)() as db:
            IdentityService(db, get_settings()).create_owner(
                organization_name="NEXUS AI", email=email, display_name=name, password=password
            )
    finally:
        engine.dispose()


def main() -> int:
    root = new_window("NEXUS AI")
    result = [CANCELLED]
    tk.Label(root, text="Crie a sua conta", font=("Segoe UI Semibold", 18), bg=CANVAS, fg=INK).pack(
        anchor="w"
    )
    tk.Label(
        root,
        text="Ela fica só neste computador. A senha precisa de 12 caracteres ou mais.",
        font=("Segoe UI", 11),
        bg=CANVAS,
        fg=MUTED,
    ).pack(anchor="w", pady=(6, 12))

    fields: list[tk.Entry] = []
    for label, hidden in (
        ("Nome", False),
        ("E-mail", False),
        ("Senha", True),
        ("Repita a senha", True),
    ):
        tk.Label(root, text=label, font=("Segoe UI", 11), bg=CANVAS, fg=INK).pack(anchor="w")
        entry = tk.Entry(root, font=("Segoe UI", 12), width=42, show="•" if hidden else "")
        entry.pack(fill="x", pady=(2, 12), ipady=4)
        fields.append(entry)

    message = tk.Label(root, font=("Segoe UI", 11), bg=CANVAS, fg=DANGER, justify="left")
    message.configure(wraplength=420)
    message.pack(anchor="w")

    def submit(_event: object = None) -> None:
        name, email, password, repeated = (field.get() for field in fields)
        found = problem(name, email, password, repeated)
        if found is None:
            try:
                create(name, email, password)
            except AppError as error:
                found = error.message
        if found:
            message.configure(text=found)
            return
        result[0] = CREATED
        root.destroy()

    tk.Button(
        root,
        text="Criar conta",
        command=submit,
        font=("Segoe UI Semibold", 12),
        bg=ACCENT,
        fg="white",
        activebackground=INK,
        activeforeground="white",
        relief="flat",
        padx=18,
        pady=6,
    ).pack(anchor="w", pady=(12, 0))
    root.bind("<Return>", submit)
    center(root)
    # A janela "Abrindo" já está na tela; esta precisa ficar na frente.
    root.attributes("-topmost", True)
    root.after(400, lambda: root.attributes("-topmost", False))
    fields[0].focus_force()
    root.mainloop()
    return result[0]


if __name__ == "__main__":
    raise SystemExit(main())
