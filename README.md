# NEXUS AI: The Autonomous Corporation

Uma empresa virtual operada por 47 agentes de IA em 10 departamentos, com aprovação humana para toda ação externa.

![Dashboard da demonstração, com a caixa de pedido no topo e os agentes por departamento](docs/images/dashboard.jpg)

A imagem é da demonstração, com dados fictícios. Ela abre no seu computador sem IA e sem conta: veja [Instalar no Windows](#instalar-no-windows).

**Estado atual: as dez sprints da especificação estão construídas.** A publicação em um servidor está pronta, mas ainda não foi feita.

- **Agentes e missões.** 47 agentes, cada um com missão, limites e permissões. O CEO planeja, o COO valida, você aprova, a equipe executa, outro agente revisa e o CEO entrega o relatório.
- **Ações só com aprovação.** Salvar um arquivo ou enviar um e-mail espera a sua decisão e acontece uma única vez. Pagamentos são sempre bloqueados.
- **Números com origem.** 30 skills calculam em código, e cada dado de fora guarda de onde veio. Seis fontes, como IBGE e Banco Central, funcionam sem cadastro, e outras quatro são opcionais.
- **Memória e documentos.** Os agentes leem o que cada um pode ler, e só usam memórias aprovadas por você.
- **Workflows, rastro e custos.** Oito trabalhos prontos, como recrutamento e análise de concorrentes. Cada etapa mostra tempo e custo.
- **Segurança.** Segundo fator, auditoria que não se altera, conta limitada no banco e backup restaurado toda semana.

Só 10 dos 47 agentes e um dos oito workflows foram avaliados com o Claude de verdade. As outras limitações estão no [roadmap](docs/roadmap.md).

| Documento | Para quê |
|---|---|
| [Estudo de caso](docs/case-study.md) | O problema, as escolhas e os resultados medidos |
| [Roteiro da demonstração](docs/demo-script.md) | Apresentar em cinco minutos ou gravar um vídeo |
| [Publicar](docs/deployment.md) | Colocar em um servidor, com HTTPS |
| [Operar](docs/operations.md) | Backup, acesso, vazamentos e problemas |
| [Arquitetura ilustrada, em PDF](arquitetura/NEXUS-AI-Arquitetura.pdf) | Cada aba, cada fluxo e o que falta decidir, com imagens |
| [Arquitetura](docs/architecture/overview.md) e [decisões](docs/architecture/decisions/) | Como funciona e por quê |

## Instalar no Windows

Não é preciso digitar comandos para instalar:

1. Baixe o [ZIP do projeto](https://github.com/Jaolimas/nexus-ai/archive/refs/heads/main.zip) e escolha **Extrair tudo**.
2. Na pasta extraída, dê dois cliques em **Instalar-NEXUS.cmd**. Se faltar o Node.js ou o uv, ele pergunta antes de instalar.
3. Use os atalhos criados na área de trabalho. A NEXUS abre como aplicativo, em janela própria:
   - **NEXUS AI (demonstração):** empresa fictícia, só leitura, sem conta e sem IA.
   - **NEXUS AI:** a sua empresa. Na primeira vez, ela pede nome, e-mail e senha. Para os agentes trabalharem, [ative a IA](#ativar-a-ia) com a sua própria conta.

O terminal só aparece durante a instalação. Fechar a janela da NEXUS encerra tudo, e ela avisa antes se os agentes estiverem trabalhando. A janela usa o Edge ou o Chrome, com um perfil separado do seu. Se mover a pasta, rode o instalador de novo.

O Windows pode avisar que o arquivo veio da internet, porque ele não tem assinatura digital paga. O conteúdo está em [Instalar-NEXUS.cmd](Instalar-NEXUS.cmd) e [nexus.ps1](scripts/windows/nexus.ps1), para você conferir antes.

## Iniciar por comandos

Para desenvolver, ou em macOS e Linux. Requisitos: Python 3.12 ou 3.13, Node.js 22.22 ou mais recente (LTS), e o uv (`python -m pip install --user uv`).

```powershell
npm run setup
npm run dev
```

Em outro terminal, com a aplicação aberta, crie a sua conta. Isso só é possível uma vez:

```powershell
npm run create-owner
```

Acesse http://localhost:3000 e, em **Minha conta**, ligue o segundo fator. A documentação da API fica em http://127.0.0.1:8000/docs (desativada em produção).

Na primeira execução, `npm run dev` cria um `.env` com segredos aleatórios e inicia um PostgreSQL 18 com pgvector, real, e um **emulador** de Redis. Os dados ficam em `~/.nexus-ai`, fora do projeto. Altere com `NEXUS_LOCAL_DIR`.

### Ativar a IA

Há dois jeitos, escolhidos por `AI_PROVIDER` no `.env`:

- **`claude_code` (padrão do `npm run dev`):** usa o Claude Code instalado no computador, com o seu próprio login. O uso desconta do limite do seu plano do Claude. Não precisa de chave. É só para uso pessoal, no seu computador: a NEXUS recusa essa opção em produção.
- **`anthropic`:** usa uma chave da API, em `ANTHROPIC_API_KEY`, criada em https://platform.claude.com/keys/api-keys. É cobrada à parte da assinatura. É a opção para publicar a NEXUS ou atender outras pessoas. Os planos Max, Ultra e Team incluem [créditos mensais de API](https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers); Free, Pro e Enterprise não.

1. Rode `npm run check-ai`. Ele faz uma chamada real e mínima. Se o login tiver expirado, rode `npm run connect-ai`.
2. Reinicie `npm run dev`, abra um agente em Funcionários e clique em **Ativar agente**. Para criar missões, ative pelo menos o CEO e o COO. Para um workflow, abra-o e clique em **Ativar equipe**.

`AI_BUDGET_24H_USD` limita o gasto estimado em 24 horas (padrão: US$ 2). Com o login do Claude, o valor é só uma referência de consumo. Com a chave, defina também um limite no Console. `AI_MISSION_BUDGET_USD` é o limite sugerido para cada missão (padrão: US$ 1,50). `AI_MODEL` escolhe o modelo:

| Modelo | Entrada / saída, por milhão de tokens |
|---|---|
| `claude-opus-5-6` (padrão) | US$ 4 / US$ 20 |
| `claude-sonnet-5-6` | US$ 2 / US$ 10 |
| `claude-haiku-5-5` | US$ 0,10 / US$ 0,50 (até 100 mil tokens de entrada) |

### Fontes externas

IBGE, Banco Central, Agência Brasil, Open-Meteo, NVD e a leitura de páginas funcionam sem cadastro. Quatro são opcionais e gratuitas, com um valor no `.env`:

| Variável | Para quê | Onde criar |
|---|---|---|
| `NEWS_API_KEY` | Pesquisar notícias por assunto | https://newsapi.org/register |
| `ALPHA_VANTAGE_API_KEY` | Cotações de ações | https://www.alphavantage.co/support/#api-key |
| `DADOS_ABERTOS_API_KEY` | Pesquisar dados do governo federal | https://dados.gov.br, em Minha Conta |
| `SEC_CONTACT_EMAIL` | Demonstrações de empresas dos Estados Unidos | Um e-mail seu, enviado à SEC em cada consulta |

Reinicie a NEXUS e use **Testar** em Integrações. As condições de cada fonte aparecem nessa tela. Os planos gratuitos da NewsAPI e da Open-Meteo não permitem uso comercial.

### Ações com aprovação

Salvar arquivos funciona sem configuração: eles vão para `~/.nexus-ai/exports`, ou para a pasta em `EXPORT_DIR`. As outras são opcionais e pedem variáveis no `.env`:

| Ação | Variáveis | Onde obter |
|---|---|---|
| Mensagem em um canal | `MESSAGE_WEBHOOK_URL` | Discord: Editar canal, Integrações, Webhooks. Slack: [Incoming Webhooks](https://api.slack.com/messaging/webhooks) |
| E-mail | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` | No Gmail, `smtp.gmail.com` e uma [senha de app](https://myaccount.google.com/apppasswords) |

Reinicie a NEXUS depois. Um pedido vence em 72 horas, ou no prazo de `APPROVAL_TTL_HOURS`.

### Documentos e memória

Envie documentos em **Documentos** e registre preferências e decisões em **Memória**. Para a busca encontrar também pelo significado, baixe uma vez o modelo local. É gratuito, ocupa cerca de 130 MB e depois funciona sem internet:

```powershell
npm run download-search-model
```

Sem ele, a busca usa só as palavras do texto.

### Langfuse (opcional)

O rastro já aparece nas páginas de missões e tarefas. Para enviá-lo também ao [Langfuse](https://langfuse.com), preencha `LANGFUSE_PROJECT_ID` e `LANGFUSE_SECRET_KEY`. Vão só nomes, tempos, tokens e custos.

### Com Docker

1. Copie `.env.example` para `.env` e troque os valores `replace_me`. A senha em `POSTGRES_PASSWORD` e em `DATABASE_URL` deve ser a mesma.
2. Rode `docker compose up -d --wait`.
3. Rode `npm run dev`, que passa a usar esses serviços.

## Comandos

| Comando | Efeito |
|---|---|
| `npm run demo` | Empresa fictícia, em um banco separado, só leitura e sem IA |
| `npm run dev` | Serviços locais, migrations, API e interface |
| `npm run test` | Testes do backend, com PostgreSQL real, e da interface |
| `npm run check` | Lint, formatação e tipos |
| `npm run build` | Build de produção da interface |
| `node scripts/architecture_pdf/capture.mjs` | Fotografa as telas da demonstração, com `npm run demo` aberto |
| `node scripts/architecture_pdf/build.mjs` | Gera o PDF da arquitetura |
| `python -m uv run python -m backend.cli sync-catalog` | Aplica o quadro de cargos e registra as skills (o `dev` já faz isso) |
| `python -m uv run python -m backend.skills.build` | Atualiza schemas e versões depois de mudar uma skill |
| `npm run check-ai` | Testa a chave e o modelo de IA com uma chamada real |
| `npm run download-search-model` | Baixa o modelo local da busca por significado |
| `npm run reset-password` | Troca uma senha e encerra as sessões da pessoa |
| `npm run reset-mfa` | Desliga o segundo fator de quem perdeu o celular e os códigos |
| `npm run backup`, `npm run backup:check` | Grava uma cópia do banco, ou restaura a última em um banco temporário e confere |
| `npm run benchmark` | Mede a API com um ano de uso sintético, em um banco temporário |
| `npm run production-env -- DOMÍNIO` | Cria os segredos da publicação |

Para criar uma migration: `python -m uv run alembic revision --autogenerate -m "descrição"`. Revise o arquivo gerado antes de aplicar.

## Estrutura

```
apps/api      HTTP: rotas finas, middlewares, dependências
apps/web      Next.js
backend       Regras de negócio: core, identity, audit, organization, agents, missions, workflows, skills, integrations, approvals, knowledge, observability, ai, system, demo
database      Migrations e o quadro de cargos (seeds)
deploy        Imagens, Compose de produção e proxy
scripts       Ambiente local, backup e medição
tests         unit, integration, security, evaluation (modelo real, só sob pedido)
docs          Arquitetura, decisões, publicação, operação e estudo de caso
```

## Problemas comuns

- **"A porta 3000/8000 já está em uso":** a NEXUS já está aberta em outro terminal.
- **"O PostgreSQL local não iniciou":** veja `~/.nexus-ai/postgres.log`.
- **Lentidão ou arquivos bloqueados no OneDrive:** `node_modules` e `.venv` têm dezenas de milhares de arquivos. Prefira manter o projeto fora do OneDrive, por exemplo em `C:\dev`.
- **"Muitas tentativas" ao entrar:** o limite é de 10 tentativas por conta a cada 15 minutos.
