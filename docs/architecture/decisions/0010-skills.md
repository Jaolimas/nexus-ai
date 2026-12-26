# 0010. Skills: código, com origem conferida e versão registrada

Data: 26/12/2026

## Contexto

A especificação pede 30 skills reutilizáveis, com dono, versão, schemas, permissões e testes, e que as determinísticas usem código em vez de raciocínio do modelo. Esta sprint entrega o sistema e 15 skills.

## Decisão

Uma skill é uma pasta em `backend/skills/<id>`:

| Arquivo | Para quê |
|---|---|
| `metadata.yaml` | Nome, versão, categoria, cargo responsável, permissões |
| `instructions.md` | O que o modelo lê junto com o schema. Curto, porque vai em toda chamada |
| `SKILL.md` | Documentação para pessoas, mostrada na tela |
| `implementation.py` | `Input`, `Output` e `run` |
| `example.json` | Exemplo de demonstração, usado na tela e nos testes |
| `schemas/*.json` | Gerados do código por `python -m backend.skills.build` |
| `tests/test_skill.py` | Valores conhecidos, casos-limite e erros |

- **As 15 são código, sem IA.** O modelo escolhe a skill e monta a entrada; a conta é sempre a mesma.
- **Cada skill é uma ferramenta do modelo.** Só as do próprio agente entram no pedido.
- **Quem decide:** a definição do agente (YAML) diz quais skills ele pode ter. Uma pessoa pode desligar e religar dentro dessa lista, com auditoria. Nem a tela nem o agente acrescentam skills.
- **Fases de planejar, revisar e relatar uma missão** não recebem skills. As tarefas recebem.

## Origem dos números

Toda entrada diz de onde veio: `pedido`, uma consulta (`R1`) ou uma tarefa (`T1`). Uma fonte que não existe é recusada. Nas skills de cálculo, cada número da entrada é procurado no texto das fontes citadas. Se algum não estiver lá:

1. o resultado sai com `unverified` e a lista desses números;
2. uma afirmação apoiada só nele não é aceita como fato, e a resposta volta ao agente para correção;
3. a marca passa adiante: outra conta que cite esse resultado também fica marcada.

Isso acha números inventados. Não prova que o número foi usado no lugar certo. Ajustes inteiros, como quantos meses prever, não são conferidos.

## Isolamento

Uma skill recebe a entrada e os textos já consultados. Não recebe banco, rede, arquivos nem segredos, e um teste recusa importações fora de uma lista curta. As entradas têm tamanho máximo, no lugar de um processo separado com tempo limite. É suficiente para código do próprio repositório. Skills de terceiros exigiriam outro isolamento.

## Versões

A impressão digital cobre código, metadados, instruções e os módulos de `library` usados. `versions.lock.json` guarda uma por versão. Mudar a skill sem aumentar a versão falha no build, no teste e no `sync-catalog`. Cada uso grava a versão em `agent_run_steps.skill_version`. O executor e `contracts.py` ficam fora da impressão digital: mudá-los exige avaliar todas as skills.

## Diferenças em relação à especificação

- Não há tabelas `skills` e `tools`: a identidade delas é o repositório. `skill_versions` guarda o histórico, e `agent_skills`, só as escolhas das pessoas.
- `lead_scoring`, `campaign_analysis` e `statistical_analysis` estão prontas e testadas, mas nenhum agente pronto as usa. Os cargos delas chegam na Sprint 9.

## Consequências

- Cada skill soma perto de 500 a 1.000 caracteres a cada chamada. No Windows, o pedido ao Claude Code passa pela linha de comando, que aceita 32.767. Um teste mantém cada agente abaixo de 30.000.
- Dados grandes não cabem: as skills trabalham com tabelas pequenas, que o modelo transcreve. Ler arquivos inteiros depende da leitura de documentos, na Sprint 8.
- Previsões usam métodos simples, comparados no próprio histórico. O erro aparece junto.

## Avaliação

Em 26/12/2026, três casos fictícios com o Claude Opus 5.6 (`tests/evaluation/test_skills_use.py`). Os três agentes escolheram a skill esperada e copiaram os dados certos. A avaliação achou um defeito: `fact_checking` aceitava um número que só aparecia na própria pergunta. Agora o número precisa estar no trecho citado, com teste. É uma amostra pequena.
