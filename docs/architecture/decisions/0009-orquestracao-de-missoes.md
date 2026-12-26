# 0009. O LangGraph coordena as missões; a NEXUS guarda os resultados

**Decisão.** Uma missão é um grafo do LangGraph (`backend/missions/workflow.py`) com checkpoints no PostgreSQL, no schema `langgraph`. O grafo só sabe em que etapa está. Plano, tarefas, entregas, revisões e gastos ficam nas tabelas da NEXUS, e cada chamada a um agente continua passando pelo runtime da [decisão 0006](0006-motor-de-agentes.md).

**Motivo.** Pausar por horas à espera de uma pessoa, rodar tarefas em paralelo e retomar depois de uma queda são problemas que o LangGraph já resolve. Deixar os dados fora dele evita duas fontes da verdade e permite trocá-lo.

## O fluxo

1. O CEO cria um plano com 3 a 6 tarefas, cada uma com responsável, dependências e critérios de aceite.
2. O COO valida. Se reprovar, o CEO corrige uma vez; o que restar de ressalva aparece para a pessoa.
3. **A pessoa aprova, pede mudanças ou recusa.** Nenhuma tarefa roda antes disso.
4. Tarefas sem dependência pendente rodam ao mesmo tempo. Quem depende recebe as entregas anteriores.
5. Outro agente revisa cada entrega, critério por critério. Se faltar algo, há uma correção; depois disso, a tarefa falha.
6. O CEO escreve o relatório, citando as tarefas.

## Regras que o código aplica

| Regra | Como |
|---|---|
| Só agentes ativos na linha do CEO recebem tarefas | O plano é recusado e devolvido se citar outro cargo |
| Sem ciclos | Uma tarefa só depende de tarefas anteriores |
| Ninguém revisa o próprio trabalho | O revisor é o primeiro ativo entre Chief of Staff, COO e CEO que não seja o autor |
| Missão não é declarada concluída com falhas | Tarefa obrigatória sem aprovação: "Falhou". Só opcional: "Concluída em parte" |
| Aprovar só o que foi lido | A decisão informa a versão do plano; se ele mudou, é recusada |
| Permissões | São as de quem criou a missão, relidas a cada execução |
| Gasto | Limite por missão, escolhido ao criar, além do limite de 24 horas |
| Uma missão em andamento por organização | As que esperam decisão ou estão interrompidas não contam |

## Falhas

- **Do agente:** resposta inválida ou prazo esgotado dão direito a uma nova tentativa. Limite de tamanho, de custo ou recusa do modelo não, porque repetir daria no mesmo. Depois disso a tarefa falha, e as que dependem dela não são feitas.
- **Do provedor ou do orçamento** (login expirado, limite do plano, gasto): a missão fica "Interrompida" e pode ser retomada. O que terminou não é refeito nem pago de novo.
- **Do processo:** a execução renova um sinal de vida a cada 10 segundos. Sem ele por 60 segundos, a missão fica retomável. Um processo antigo que volte não consegue mais gravar na missão.

A retomada é sempre uma ação da pessoa, porque gasta.

## Consequências

- As missões ainda rodam em threads da API. Um worker separado fica para a Sprint 10.
- Uma chamada em andamento no momento da queda é paga e refeita. Tarefas simultâneas podem passar um pouco do limite de gasto.
- O acompanhamento usa SSE (`GET /missions/{id}/events`): o servidor consulta o banco a cada segundo por conexão aberta e a encerra em 50 segundos, para conferir a sessão de novo. O navegador reconecta do ponto em que parou.
- Os checkpoints são apagados quando a missão termina. O LangSmith, que vem como dependência do LangGraph, fica desligado: nada é enviado a ele.
- A aprovação do plano não autoriza ações externas. Cada uma tem a sua, antes do relatório ([0012](0012-central-de-aprovacoes.md)).
