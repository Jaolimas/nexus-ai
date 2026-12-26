from backend.ai.anthropic_provider import AnthropicProvider
from backend.ai.claude_code_provider import ClaudeCodeProvider, find_claude_code
from backend.ai.ports import ModelProvider
from backend.core.config import Settings

DEMO = "Esta é uma demonstração, e nela os agentes não trabalham."
NO_KEY = "Falta a chave de IA. Preencha ANTHROPIC_API_KEY no .env e reinicie a NEXUS."
NO_PROGRAM = (
    "O Claude Code não foi encontrado neste computador. Instale o aplicativo do Claude, ou use uma "
    "chave: AI_PROVIDER=anthropic e ANTHROPIC_API_KEY no .env."
)


def build_provider(settings: Settings) -> tuple[ModelProvider | None, str | None]:
    """Devolve o provedor escolhido ou o motivo de ele não estar disponível."""
    if settings.demo_mode:
        return None, DEMO
    if settings.ai_provider == "claude_code":
        if not (settings.claude_code_path or find_claude_code()):
            return None, NO_PROGRAM
        return ClaudeCodeProvider(settings.claude_code_path), None
    if settings.anthropic_api_key is None:
        return None, NO_KEY
    return AnthropicProvider(settings.anthropic_api_key.get_secret_value()), None
