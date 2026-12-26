# 0006. Um motor próprio executa todos os agentes

**Decisão.** Cada agente é um arquivo YAML em `backend/agents/employees/`, com instruções, ferramentas, permissões e limites. Um único runtime (`backend/agents/runtime.py`) executa todos. Os modelos de IA ficam atrás da interface `ModelProvider`, hoje implementada para a API do Claude (decisão 0007).

**Motivo.** O laço "chamar o modelo, atender às ferramentas, validar a resposta" é curto, e é nele que permissões, limites e registro são aplicados. Mantê-lo no projeto deixa esses controles visíveis e testáveis. O LangGraph coordena missões entre agentes e chama este runtime (decisão 0009).

## Regras que o código aplica, e não apenas o prompt

| Regra | Como |
|---|---|
| Só ferramentas autorizadas | Lista do agente, somada às permissões de quem fez o pedido. Recusas viram evento de segurança |
| Agente não muda as próprias permissões | A definição vem do repositório e é imutável durante a execução |
| Limites | Etapas, consultas, tokens, tempo e custo por tarefa; gasto por organização em 24 horas; tarefas simultâneas |
| Delegação | Só a um subordinado direto e ativo, com máximo de tarefas e de níveis. O gasto conta também para quem delegou |
| Fato exige fonte | A resposta é recusada se citar uma consulta que não aconteceu ou afirmar um fato sem fonte |
| Nada externo é executado | Todas as ferramentas atuais só leem. `proposed_actions` vira um pedido, que só uma pessoa aprova ([0012](0012-central-de-aprovacoes.md)) |
| Parar | Cancelar a tarefa ou pausar o agente interrompe antes da próxima chamada ao modelo |

A exigência de fonte garante que a consulta citada existiu, não que o texto a interpretou bem. Por isso a interface pede conferência.

## Consequências

- **Preço desconhecido, sem execução.** Um modelo fora da tabela em `backend/ai/pricing.py` é recusado, porque não haveria como limitar o gasto. Ao trocar de modelo, confira o preço e atualize a tabela.
- **O limite de custo é por estimativa.** Antes de cada chamada, a saída máxima é reduzida ao que cabe no orçamento. Tarefas simultâneas podem ultrapassar o limite de 24 horas pelo valor das chamadas já em andamento.
- **Uma chamada que falha por prazo é registrada com custo zero**, embora o provedor possa cobrá-la.
- **As tarefas rodam em threads da API.** Reiniciar a API encerra as que estão em andamento, com registro. Só missões podem ser retomadas (decisão 0009). O limite de simultâneas vale para toda a organização, pois é contado no banco.
- **O texto da tarefa e os resultados das consultas são enviados à Anthropic** para processamento. A NEXUS reenvia a conversa a cada chamada. O Opus 5.6 exige retenção de dados por 30 dias.
- **Memória individual e compartilhada** não existe ainda; chega na Sprint 8. O agente consulta trabalhos anteriores pela ferramenta `recent_work`.

## Ativação

Um cargo só pode ser ativado se tiver definição válida e a IA estiver configurada, e a ativação é uma ação de uma pessoa, auditada. Isso garante que o motor foi testado, mas não a qualidade das respostas com o modelo real, que precisa ser avaliada com uma chave.
