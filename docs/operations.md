# Operar

Nos comandos abaixo, `dc` é `docker compose -f deploy/docker-compose.yml`. No computador, use os comandos `npm` indicados.

## Rotina

| Quando | O quê |
|---|---|
| Todo dia, sozinho | Backup, limpeza de dados antigos |
| Toda semana, sozinho | Restauração do último backup em um banco temporário |
| Toda semana, você | Ver Custos de IA e Sistema, e copiar um backup para fora do servidor |
| Todo mês | Atualizar o servidor e as dependências, e conferir se o CI passou |

## Backup

O serviço `backup` grava em um volume do próprio servidor. **Isso não protege contra a perda do servidor.** Copie os arquivos para outro lugar, cifrados: eles têm os dados da empresa.

| No computador | No servidor | Efeito |
|---|---|---|
| `npm run backup` | `dc run --rm backup run` | Grava uma cópia agora |
| `npm run backup:check` | `dc run --rm backup check` | Restaura a última cópia em um banco temporário e confere |
| `npm run backup:restore -- ARQUIVO --database NOME` | `dc run --rm backup restore ARQUIVO --database NOME` | Restaura em um banco novo ou vazio |

No computador, a NEXUS precisa estar aberta, e as cópias ficam em `~/.nexus-ai/backups`. Ficam as sete últimas diárias e quatro semanais; mude com `BACKUP_KEEP_DAYS` e `BACKUP_KEEP_WEEKS`.

Um dado apagado na NEXUS continua nas cópias até elas vencerem.

### Restaurar

1. Pare a escrita: `dc stop api worker`.
2. Restaure em um banco novo: `dc run --rm backup restore /backups/ARQUIVO --database nexus_restaurado`.
3. Aponte `DATABASE_URL`, `MIGRATION_DATABASE_URL` e `BACKUP_DATABASE_URL`, em `deploy/docker-compose.yml`, para o banco novo.
4. Rode `dc up -d`. O `prepare` refaz a conta limitada e as permissões.
5. Entre com o segundo fator. Se ele for recusado, `APP_SECRET_KEY` não é a mesma do backup. Recupere a chave, ou use `reset-mfa`.

Só apague o banco antigo depois de conferir o novo.

## Acesso

| Situação | No computador | No servidor |
|---|---|---|
| Esqueceu a senha | `npm run reset-password` | `dc exec api python -m backend.cli reset-password` |
| Perdeu o celular e os códigos | `npm run reset-mfa` | `dc exec api python -m backend.cli reset-mfa` |

Os dois encerram as sessões da pessoa e ficam na auditoria.

## Se um segredo vazar

- **Chave do Claude ou de uma fonte:** revogue no site do provedor, crie outra, troque em `deploy/app.env` e rode `dc up -d`.
- **`APP_SECRET_KEY`:** troque o valor e rode `dc up -d`. Todas as sessões acabam, e cada pessoa precisa de `reset-mfa`.
- **Senha do banco:** troque com `ALTER ROLE` no PostgreSQL e em `deploy/.env`. Mudar só o arquivo deixa a NEXUS sem acesso.

## Dados pessoais

- Consultas a fontes e leituras sem uso saem em `RETENTION_DAYS` (90). Registros de acesso, com IP, ficam seis meses. A auditoria não é apagada.
- Documentos e memórias saem pela interface. O trecho já citado em uma tarefa antiga fica nela.
- O conteúdo das tarefas vai para a Anthropic, que o processa. Não envie dado pessoal que não seja necessário.
- Este texto não substitui uma avaliação jurídica sobre a LGPD.

## Desempenho

`npm run benchmark` cria um banco temporário com um ano de uso sintético (3 mil missões, 30 mil tarefas, 200 mil registros de auditoria) e mede 26 leituras da API. Leva cerca de meio minuto.

Em um banco grande, a migration 0010 cria sete índices e bloqueia a escrita nas tabelas enquanto isso. Atualize em um horário sem uso.

## Demonstração

A faixa e o bloqueio de escrita dependem de `DEMO_MODE=true`. Nunca desligue essa opção em um banco de demonstração: recrie o ambiente.

O pedido de aprovação do exemplo vence em 30 dias, e as datas envelhecem. Para renovar, apague só os volumes da demonstração e suba de novo:

```sh
dc down --volumes
dc up -d
```

**Esse comando apaga o banco.** Confira antes que você está no servidor da demonstração.

## Problemas

| Sintoma | O que ver |
|---|---|
| O site não abre | `dc ps` e `dc logs caddy`. Sem certificado: o domínio aponta para o servidor, e as portas 80 e 443 estão abertas? |
| Erro em todas as telas | `dc logs prepare`: uma migration falhou. A API só abre depois dela |
| "Muitas tentativas" ao entrar | Dez por conta a cada 15 minutos. Espere |
| O código do aplicativo é recusado | O relógio do celular ou do servidor está errado. Um código só vale uma vez |
| Tarefa parada em fila | `dc logs worker`. Sem worker, nada é executado |
| "O limite de gasto foi atingido" | Custos de IA. O limite é `AI_BUDGET_24H_USD`, em `deploy/app.env` |
| IA indisponível | Chave revogada ou sem créditos. Veja o erro na tarefa |
| Disco cheio | `docker system df`. Reduza `BACKUP_KEEP_DAYS`, ou apague imagens antigas com `docker image prune` |

Todo erro na tela traz um código. Procure por ele em `dc logs api`: ele liga a tela, o log e a auditoria.
