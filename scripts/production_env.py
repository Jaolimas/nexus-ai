"""Cria deploy/.env e deploy/app.env com segredos novos. Nunca sobrescreve nem mostra valores.

`npm run production-env -- nexus.exemplo.com` prepara a empresa; `--demo`, a demonstração.
"""

import argparse
import os
import re
import secrets
import sys
from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
_DOMAIN = re.compile(r"localhost|([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}")


def write(path: Path, content: str) -> None:
    # "x" falha se o arquivo já existe: trocar as senhas de um banco em uso o deixaria inacessível.
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as file:
        file.write(content)


def main(argv: list[str] | None = None, folder: Path = DEPLOY) -> int:
    parser = argparse.ArgumentParser(prog="production-env")
    parser.add_argument("domain", help="o endereço do site, sem https://")
    parser.add_argument("--demo", action="store_true", help="site público só de demonstração")
    args = parser.parse_args(argv)
    if not _DOMAIN.fullmatch(args.domain):
        print("Erro: informe só o domínio, como nexus.exemplo.com", file=sys.stderr)
        return 1
    existing = [name for name in (".env", "app.env") if (folder / name).exists()]
    if existing:
        print(f"Erro: já existe {' e '.join(existing)} em {folder}. Nada mudou.", file=sys.stderr)
        return 1
    # hex: entra em endereços de conexão sem precisar de escape.
    password = {name: secrets.token_hex(24) for name in ("postgres", "app", "redis")}
    write(
        folder / ".env",
        "# Lido pelo Docker Compose. Não commite.\n"
        f"NEXUS_DOMAIN={args.domain}\n"
        f"DEMO_MODE={'true' if args.demo else 'false'}\n"
        "# company liga o worker e o backup. A demonstração não usa nenhum dos dois.\n"
        f"COMPOSE_PROFILES={'' if args.demo else 'company'}\n"
        f"POSTGRES_PASSWORD={password['postgres']}\n"
        f"APP_DB_PASSWORD={password['app']}\n"
        f"REDIS_PASSWORD={password['redis']}\n"
        "BACKUP_KEEP_DAYS=7\n"
        "BACKUP_KEEP_WEEKS=4\n",
    )
    write(
        folder / "app.env",
        "# Lido pela API e pelo worker. Não commite. As outras variáveis estão no .env.example.\n"
        "# Guarde uma cópia desta chave fora do servidor: sem ela, um backup restaurado perde o\n"
        "# segundo fator de todas as pessoas.\n"
        f"APP_SECRET_KEY={secrets.token_urlsafe(48)}\n"
        "AI_PROVIDER=anthropic\n"
        "ANTHROPIC_API_KEY=\n"
        "AI_BUDGET_24H_USD=2.00\n",
    )
    print(f"Criei .env e app.env em {folder}, com segredos novos.")
    if not args.demo:
        print("Preencha ANTHROPIC_API_KEY em deploy/app.env antes de abrir.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
