# Arquitetura

```
Navegador -> Next.js (3000) --/api--> FastAPI (8000) -> serviços em backend/ -> PostgreSQL + pgvector
                                                                             -> Redis
```

Com `EXECUTION_MODE=worker`, um processo à parte (`backend/worker.py`) executa os agentes, com o PostgreSQL como fila. Em produção, o Caddy fica na frente dos dois, com TLS.

O navegador só conversa com a origem do Next.js, que encaminha `/api` ao backend. Não há CORS, e nenhuma chave chega ao frontend.

## Camadas

- `apps/api/routes` valida entrada e saída e delega. Não contém regra de negócio.
- `backend/<domínio>` contém modelos e serviços. Não importa nada de `apps`.
- `apps/api/dependencies` resolve sessão e permissão. Uma rota protegida declara `require_permission("código")`.

## Interface

- Páginas que só leem são Server Components e usam `load()`, em `services/server-api.ts`: 401 leva ao login, 403 mostra "sem acesso", 404 mostra "não existe" e o resto vai para `error.tsx`.
- Telas que se atualizam sozinhas usam `usePolling()`. Se a leitura falha, os dados antigos continuam visíveis, com aviso e horário.
- `components/ui` é o design system. As cores vêm só dos tokens em `app/globals.css`, claros e escuros. A classe `glass` é só para o que flutua, `card` para o conteúdo e `font-voice` para o texto escrito por um agente. Veja a [decisão 0016](decisions/0016-identidade-visual.md).
- Os filtros ficam na URL.

## Agentes

```
POST /agents/{código}/runs -> AgentService.start -> thread -> AgentRuntime -> ModelProvider (Claude)
                                                                -> ferramentas (só leitura)
                                                                -> fontes externas (DataGateway)
                                                                -> outro agente, se delegar
```

- `backend/ai` define o contrato com modelos, os adaptadores do Claude (login do Claude Code ou chave da API) e os preços.
- `backend/agents` contém definições (`employees/*.yaml`), ferramentas, runtime e uso.
- `agent_runs` guarda cada tarefa, com modelo, versão e hash das instruções; `agent_run_steps`, cada consulta; `llm_usage`, cada chamada ao modelo, inclusive as que falham.
- Para criar um agente: adicione o YAML com um código do quadro de cargos, inclua testes e avalie com o modelo real antes de ativar.

As regras e os limites estão na [decisão 0006](decisions/0006-motor-de-agentes.md).

## Skills

```
AgentRuntime -> executor -> valida a entrada -> confere fontes e números -> run() -> resultado com versão
```

- `backend/skills/<id>` tem uma skill por pasta; `library`, o que elas dividem; `executor.py`, as regras comuns; `service.py`, versões, liberação por agente e uso.
- `skill_versions` guarda o histórico; `agent_skills`, o que uma pessoa desligou; `agent_run_steps.skill_version`, a versão usada.
- Para mudar uma skill: aumente `version` em `metadata.yaml` e rode `python -m uv run python -m backend.skills.build`.

As regras estão na [decisão 0010](decisions/0010-skills.md).

## Integrações

```
AgentRuntime -> DataGateway -> cache -> limite de uso -> conector -> HttpFetch -> fonte
                                                             |-> data_records (original, dado e origem)
```

- `backend/integrations/connectors` tem um módulo por fonte; `gateway.py`, as regras comuns; `http.py`, o único acesso à internet.
- `data_records` guarda cada leitura; `integration_calls`, cada consulta; `integration_settings`, o que uma pessoa desligou; `agent_run_steps.data_record_id`, a leitura que sustenta uma resposta.
- Para criar uma fonte: escreva o conector, inclua em `registry.py`, teste com uma resposta gravada e dê a ferramenta a um agente no YAML.
- Se o formato de `data` mudar, aumente `version` do conector, para o cache antigo não ser usado.

As regras estão na [decisão 0011](decisions/0011-integracoes.md).

## Missões

```
POST /missions -> MissionService -> thread -> grafo (LangGraph) -> AgentRuntime, uma vez por etapa
                                                  |-> checkpoints (schema langgraph)
Navegador <- SSE /missions/{id}/events <- mission_events
```

- `backend/missions/workflow.py` tem as etapas; `service.py`, os casos de uso e a retomada; `contracts.py`, o formato do plano e das revisões.
- `missions`, `mission_tasks`, `mission_task_dependencies` e `mission_events` guardam o estado. As entregas e revisões são linhas de `agent_runs`, com `purpose` e `attempt`.
- Uma etapa nova precisa poder ser repetida sem efeito duplicado, porque a retomada pode executá-la de novo.

O fluxo, as regras e as falhas estão na [decisão 0009](decisions/0009-orquestracao-de-missoes.md).

## Workflows e relatórios

```
POST /workflows/{código}/runs -> respostas viram o objetivo -> MissionService, com o plano do modelo
GET /reports/{missão} -> resultado gravado da missão -> tela ou Markdown
```

- `backend/workflows/templates` tem um YAML por workflow; `registry.py` confere equipe, dependências e perguntas ao carregar.
- `backend/missions/reports.py` monta os relatórios; `backend/agents/oversight.py`, as consultas de auditoria e qualidade.
- Para mudar um workflow: edite o YAML, aumente `version` e rode os testes.

As regras estão na [decisão 0014](decisions/0014-workflows-e-relatorios.md).

## Aprovações

```
proposed_actions -> ApprovalService.propose -> approval_requests (conteúdo + hash) -> pessoa
pessoa aprova -> nova conferência -> "executing" gravado -> executor -> resultado e auditoria
```

- `backend/approvals/policy.py` tem os tipos de ação e o risco; `service.py`, as decisões; `executors.py`, o único código que age fora da NEXUS.
- `approval_requests` guarda cada pedido; `approval_policies`, os tipos que uma pessoa desligou.
- Uma rotina em `apps/api/app.py` encerra pedidos vencidos e retoma missões a cada 30 segundos.
- Para criar uma ação: escreva o executor, inclua o tipo em `contracts.py` e `policy.py`, teste as falhas e libere-a no YAML de um agente.

As regras estão na [decisão 0012](decisions/0012-central-de-aprovacoes.md).

## Documentos e memória

```
arquivo -> texto -> troca de dados sensíveis -> trechos -> PostgreSQL -> vetores (em segundo plano)
pergunta -> filtro de permissão -> palavras + vetores -> trechos com a origem
```

- `backend/knowledge/access.py` diz quem lê o quê, e toda consulta parte dele; `search.py` ordena; `service.py` tem os casos de uso; `embeddings.py`, o modelo local.
- `documents`, `document_departments` e `document_chunks` guardam os documentos; `agent_memories`, as memórias; `agent_runs.memories`, as que cada tarefa recebeu; `agent_runs.confidential`, o sigilo do resultado.
- Uma tela ou rota nova que mostre o resultado de um agente precisa chamar `require_confidential`.

## Rastro e indicadores

- `backend/observability/trace.py` monta o rastro; `metrics.py`, os indicadores; `export.py` envia os metadados ao Langfuse, se configurado.

As regras estão na [decisão 0013](decisions/0013-conhecimento-e-rastro.md).

## Requisição

`RequestContextMiddleware` gera um `correlation_id`, devolvido em `X-Correlation-ID`, incluído em todos os logs e gravado na auditoria. Erros seguem sempre o mesmo formato:

```json
{ "error": { "code": "invalid_credentials", "message": "...", "correlation_id": "..." } }
```

## Segurança

| Risco | Controle |
|---|---|
| Roubo do banco | Senhas em Argon2id; tokens de sessão guardados só como HMAC |
| Senha descoberta | Segundo fator, obrigatório em produção; cada código vale uma vez |
| Script injetado na página | Política de conteúdo com um valor novo por página |
| Força bruta | Limite por conta e por IP; se o Redis cair, o login é recusado |
| Descoberta de contas | Mesma resposta, e mesmo custo de hash, para conta inexistente e senha errada |
| CSRF | `SameSite=Lax` somado à verificação de `Origin` e `Sec-Fetch-Site` |
| Alteração da auditoria | Trigger recusa `UPDATE`, `DELETE` e `TRUNCATE` |
| Segredos em logs | Redação por nome de campo e por padrão de texto |
| Número inventado apresentado como fato | Skills conferem os números nas fontes; o runtime recusa como fato o que depende dos não achados |
| Agente fora dos limites | Lista de ferramentas, permissões de quem pediu e limites aplicados pelo runtime, não pelo prompt |
| Chave de uma fonte exposta | Fica no `.env`; não entra em logs, erros, banco nem navegador |
| Agente levado a acessar outro endereço | Lista fixa de endereços por conector, só HTTPS, sem redirecionamento. O leitor de páginas só abre endereços públicos escritos no pedido |
| Instruções escondidas em dados | Ferramentas de consulta só de leitura; o conteúdo é tratado como dado nas instruções |
| Ação externa sem autorização | O agente só descreve; executar exige a decisão de uma pessoa sobre aquele conteúdo exato |
| Ação repetida | Decisão gravada antes do efeito, transições conferidas no banco e nenhuma repetição automática |
| Instrução escondida que escolhe o destinatário | Só valem endereços que a pessoa escreveu no pedido |
| Agente que lê além do permitido | Filtro de organização, classificação e departamento antes da busca, limitado também por quem pediu |
| Conteúdo confidencial que vaza pelo resultado | O sigilo passa para a tarefa, a missão e as aprovações |
| Hipótese da IA que vira fato da empresa | Memórias sugeridas só valem depois da aprovação de uma pessoa |
| Modelo de busca adulterado | Versão fixa e hash conferido antes de carregar |
| Configuração insegura | A aplicação não inicia em produção com segredo fraco, sem https, com Redis emulado ou com a conta dona do banco |
| Endereço falso para fugir do limite | A API só aceita o endereço informado pelo Caddy |
| Dados fictícios confundidos com reais | Banco separado, faixa em todas as telas e escrita recusada |
| Perda do banco | Backup diário, restaurado e conferido toda semana |

O trigger protege contra erros da aplicação. Em produção, a API usa uma conta que não é dona das tabelas e não consegue removê-lo. Quem administra o banco ainda consegue.

As regras de produção e da demonstração estão na [decisão 0015](decisions/0015-producao-e-demonstracao.md).

## Health checks

- `/health/live`: o processo responde.
- `/health/ready`: PostgreSQL, pgvector, revisão das migrations e Redis. Retorna 503 se algum falhar.
- `/api/v1/system/status`: os mesmos dados com detalhes, para quem tem `system.read`.

Os dois primeiros são públicos, para uso de orquestradores, e não revelam versões nem erros.
