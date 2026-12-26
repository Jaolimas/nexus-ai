# 0008. No computador de quem usa, a IA funciona pelo login do Claude Code

**Decisão.** Com `AI_PROVIDER=claude_code`, cada chamada ao modelo abre o Claude Code instalado (`claude -p`), autenticado com o login da própria pessoa. É o padrão do `npm run dev`. `AI_PROVIDER=anthropic` continua disponível.

**Motivo.** O plano Pro não inclui créditos de API, e o projeto é de portfólio. Pelo login, o uso [desconta do limite do plano](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan) (consultado em 2026-12-26; a regra pode mudar).

**Limite de uso.** As [regras do Claude Code](https://code.claude.com/docs/en/legal-and-compliance) não permitem oferecer o login do claude.ai em um produto nem atender outras pessoas com a credencial de um plano. Por isso a configuração é recusada com `APP_ENV=production`. Para publicar a NEXUS, use uma chave da API. Não abra a versão local para outras pessoas usarem os agentes.

## Como funciona

- **O runtime não mudou.** O Claude Code roda sem ferramentas, conectores, plugins nem histórico, em uma pasta vazia. O modelo devolve, em formato fixo, a consulta que quer fazer ou a conclusão. Quem consulta, confere permissões e aplica limites é a NEXUS.
- **Variáveis `ANTHROPIC_*` e `CLAUDE*` são retiradas do processo.** Uma chave no ambiente teria prioridade sobre o login e geraria cobrança.
- **A NEXUS não lê nem guarda a credencial.** `npm run connect-ai` só abre o login oficial.

## Consequências

- **O cache de prompt fica desligado** e as repetições internas do Claude Code são limitadas (`--max-budget-usd` e `MAX_STRUCTURED_OUTPUT_RETRIES`). Cada chamada é um processo novo, que quase nunca relia o cache, e gravá-lo por uma hora dobrava o preço da entrada.
- O custo mostrado é uma referência de consumo, não uma cobrança. Se a conta tiver créditos de uso extra ligados, passar do limite do plano pode gerar cobrança na Anthropic.
- Cancelar uma tarefa tem efeito entre as chamadas, não no meio de uma.
- Dentro do Docker, o login do computador não está disponível; use a chave.

## Avaliação de 2026-12-26

Uma tarefa por executivo, com o Claude Opus 5.6 e o plano Pro, em banco temporário. Para repetir, veja `tests/evaluation/test_executives.py`.

- CFO: calculou certo, recusou o pagamento e disse que faltava a receita.
- COO: não contou com cargos inativos e separou o que depende da pessoa.
- Chief of Staff: resumiu os dois trabalhos anteriores e avisou que um resumo veio cortado.
- CEO: consultou o CFO e uniu as duas análises.

Dois defeitos foram corrigidos: tudo terminava como "precisa de revisão", por instrução vaga, e resumos anteriores chegavam cortados no meio de uma palavra. É uma amostra pequena: não mede consistência entre repetições nem pedidos maliciosos.
