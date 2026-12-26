"""Administração local. `python -m backend.cli --help` lista os comandos."""

import argparse
import getpass
import subprocess
import sys

import httpx2
from sqlalchemy.exc import OperationalError, ProgrammingError

from backend.agents.contracts import BRIEF
from backend.agents.tools import TOOLS
from backend.ai.claude_code_provider import clean_environment, find_claude_code
from backend.ai.factory import NO_PROGRAM, build_provider
from backend.ai.ports import ModelError, ModelRequest, UserMessage
from backend.ai.pricing import PRICES
from backend.core.config import Settings, get_settings
from backend.core.database import build_engine, build_session_factory
from backend.core.errors import AppError
from backend.demo.seed import seed_demo
from backend.identity.service import IdentityService, validate_password
from backend.knowledge.embeddings import download
from backend.organization.catalog import sync_all_organizations
from backend.skills.service import sync_versions
from backend.system.database_role import grant_app_role


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    password = getpass.getpass("Senha (mínimo de 12 caracteres): ")
    validate_password(password)
    if getpass.getpass("Repita a senha: ") != password:
        raise AppError("As senhas não coincidem.")
    return password


def _check_ai(settings: Settings) -> int:
    """Confirma acesso, modelo, formato de saída e ferramentas, com uma chamada mínima."""
    price = PRICES.get(settings.ai_model)
    provider, problem = build_provider(settings)
    if provider is None or price is None:
        print(f"Erro: {problem or 'Modelo sem preço conhecido.'}", file=sys.stderr)
        return 1
    try:
        response = provider.generate(
            ModelRequest(
                model=settings.ai_model,
                instructions="Este é um teste técnico. Use a calculadora.",
                messages=[UserMessage("Quanto é 17 * 23?")],
                tools=[tool.spec(name) for name, tool in TOOLS.items()],
                allow_tools=True,
                output_schema=BRIEF.schema,
                effort="low",
                max_output_tokens=2048,
                timeout_seconds=60,
            )
        )
    except ModelError as error:
        print(f"Erro: {error.message}", file=sys.stderr)
        return 1
    print(
        f"{settings.ai_model} respondeu. "
        f"Tokens: {response.usage.input_tokens} de entrada, {response.usage.output_tokens} de "
        f"saída. Equivale a US$ {response.usage.reported_cost or price.cost(response.usage)}."
    )
    return 0


def _connect_ai(settings: Settings) -> int:
    """Abre o login oficial do Claude no navegador. A NEXUS não vê nem guarda a credencial."""
    program = settings.claude_code_path or find_claude_code()
    if program is None:
        print(f"Erro: {NO_PROGRAM}", file=sys.stderr)
        return 1
    return subprocess.run(  # noqa: S603
        [program, "auth", "login", "--claudeai"], env=clean_environment(), check=False
    ).returncode


def _download_search_model(settings: Settings) -> int:
    directory = settings.embedding_model_path
    print(f"Baixando o modelo de busca para {directory}")
    try:
        download(directory)
    except (httpx2.HTTPError, OSError, RuntimeError) as error:
        print(f"Erro: não foi possível baixar o modelo. {error}", file=sys.stderr)
        return 1
    print("Modelo conferido. Os documentos já enviados são indexados em instantes.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="backend.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    owner = commands.add_parser("create-owner", help="cria a organização e seu proprietário")
    owner.add_argument("--organization", default="NEXUS AI")
    owner.add_argument("--name")
    reset = commands.add_parser("reset-password", help="troca a senha e encerra as sessões")
    mfa = commands.add_parser("reset-mfa", help="desliga o segundo fator e encerra as sessões")
    for command in (owner, reset, mfa):
        command.add_argument("--email")
    for command in (owner, reset):
        command.add_argument("--password-stdin", action="store_true")
    commands.add_parser("grant-app-role", help="cria a conta limitada do banco, para produção")
    commands.add_parser("seed-demo", help="preenche um banco vazio com a empresa fictícia")
    commands.add_parser("sync-catalog", help="aplica o quadro de cargos e registra as skills")
    commands.add_parser("check-ai", help="faz uma chamada mínima e real ao modelo de IA")
    commands.add_parser("connect-ai", help="entra no Claude com a sua conta, pelo navegador")
    commands.add_parser("download-search-model", help="baixa o modelo local de busca (130 MB)")
    args = parser.parse_args(argv)
    if args.command == "download-search-model":
        return _download_search_model(get_settings())
    if args.command == "connect-ai":
        return _connect_ai(get_settings())
    if args.command == "check-ai":
        return _check_ai(get_settings())

    if args.command == "grant-app-role":
        try:
            print(f"Conta da aplicação pronta: {grant_app_role(get_settings())}")
        except AppError as error:
            print(f"Erro: {error.message}", file=sys.stderr)
            return 1
        return 0

    engine = build_engine(get_settings(), migrations=args.command == "sync-catalog")
    try:
        with build_session_factory(engine)() as db:
            if args.command == "sync-catalog":
                changed = sync_all_organizations(db)
                print(f"Quadro de cargos conferido: {changed} alterações.")
                print(f"Skills conferidas: {sync_versions(db)} versões novas.")
                return 0
            if args.command == "seed-demo":
                created = seed_demo(build_session_factory(engine), get_settings())
                print("Demonstração criada." if created else "A demonstração já existe.")
                return 0
            service = IdentityService(db, get_settings())
            email = args.email or input("E-mail: ")
            if args.command == "create-owner":
                name = args.name or input("Seu nome: ")
                user = service.create_owner(
                    organization_name=args.organization,
                    email=email,
                    display_name=name,
                    password=_read_password(args.password_stdin),
                )
                print(f"Proprietário criado: {user.email}")
            elif args.command == "reset-mfa":
                service.reset_mfa(email=email)
                print("Segundo fator desligado. A pessoa entra só com a senha e cadastra de novo.")
            else:
                service.reset_password(email=email, password=_read_password(args.password_stdin))
                print("Senha trocada. Todas as sessões anteriores foram encerradas.")
    except AppError as error:
        print(f"Erro: {error.message}", file=sys.stderr)
        return 1
    except OperationalError:
        print("Erro: o banco não respondeu. Inicie-o com `npm run dev`.", file=sys.stderr)
        return 1
    except ProgrammingError:
        print("Erro: o banco não está migrado. Rode `alembic upgrade head`.", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
