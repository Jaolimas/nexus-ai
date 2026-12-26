# 0007. O Claude é o provedor de IA

**Decisão.** Os agentes usam a API do Claude, pelo SDK oficial `anthropic`. O adaptador da OpenAI foi removido.

**Conflito com a especificação.** Ela indica a OpenAI. A pessoa responsável pelo projeto pediu o Claude, para não manter uma segunda conta de IA paga em um projeto de portfólio.

**Alcance.** O contrato `ModelProvider` já isolava o provedor. Mudaram o adaptador (`backend/ai/anthropic_provider.py`), os preços, a configuração e os textos. O motor recebeu um único caso novo: descartar, e refazer uma vez, uma resposta que o Claude não conseguiu encaixar no formato pedido.

## Consequências

- **A API é cobrada à parte da assinatura do claude.ai.** Veja "Ativar a IA" no README.
- **Há um segundo caminho, pelo login do Claude Code**, na decisão 0008.
- **O modelo padrão é o `claude-opus-5-6`**, configurável em `AI_MODEL`. Modelos sem preço em `backend/ai/pricing.py` são recusados, pois sem preço não há limite de gasto.
- **Recusas de segurança encerram a tarefa como bloqueada.** A API pode repassar o pedido a outro modelo, mas isso não foi ligado: o custo seria calculado com o preço errado.
- **Memória vetorial (Sprint 8) precisará de outro modelo**, pois a API do Claude não oferece embeddings.
- **O adaptador da API ainda não completou uma chamada real.** A chave foi aceita, mas a conta estava sem crédito. Os testes usam respostas HTTP simuladas.
