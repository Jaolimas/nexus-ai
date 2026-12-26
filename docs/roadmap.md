# Roadmap

Segue a seção 19 da especificação. Uma sprint só é concluída quando está implementada, integrada e testada.

| Sprint | Entrega | Situação |
|---|---|---|
| 1. Fundação | Monorepo, API, banco, autenticação, auditoria, health checks | Concluída, com as ressalvas abaixo |
| 2. Interface | Design system, navegação, dashboard, funcionários, departamentos, organograma | Concluída, com as ressalvas abaixo |
| 3. Agent Engine | Registry, factory, runtime, limites e os quatro executivos | Concluída, com as ressalvas abaixo |
| 4. Orquestração | LangGraph, planner, dispatcher, checkpoints, retry, cancelamento | Concluída, com as ressalvas abaixo |
| 5. Skills | Registry, executor, schemas e as primeiras 15 skills | Concluída, com as ressalvas abaixo |
| 6. Integrações | IBGE, Banco Central, notícias, cotações, clima, proveniência, cache | Concluída, com as ressalvas abaixo |
| 7. Aprovações | Política de risco, hash, expiração, retomada, idempotência | Concluída, com as ressalvas abaixo |
| 8. Memória | Documentos, memória individual e compartilhada, ACL, rastro, indicadores, custos | Concluída, com as ressalvas abaixo |
| 9. Expansão | Os 47 agentes, 30 skills, oito workflows, relatórios e quatro fontes novas | Concluída, com as ressalvas abaixo |
| 10. Produção | Segundo fator, worker, retenção, desempenho, deploy, backup, demonstração | Construída; falta publicar. Veja as ressalvas |

A especificação pede validar o ciclo completo com dez agentes antes de cadastrar os outros 37. Ele foi validado com quatro; veja a [decisão 0014](architecture/decisions/0014-workflows-e-relatorios.md).

## Ressalvas da Sprint 1

- O `docker-compose.yml` não foi executado na máquina de desenvolvimento, que não tem Docker. O CI o sobe e roda os testes contra ele.
- O modo local usa um emulador de Redis. Redis real só com Docker ou servidor externo.
- MFA e CSP com nonce chegaram na Sprint 10.
- O limite por IP depende do endereço que o proxy informa. Em produção, o proxy de borda precisa sobrescrever `X-Forwarded-For`, como faz o Caddy da Sprint 10. O limite por conta não depende disso.

## Ressalvas da Sprint 2

- Os 47 cargos existem como **Previsto**. Nenhum agente trabalha antes da Sprint 3.
- O menu só mostra áreas que funcionam. As demais entram com suas sprints.
- O dashboard relê os dados a cada 10 segundos. Só a tela de uma missão recebe avisos em tempo real (SSE).
- Não há gráficos, porque ainda não há histórico para mostrar. O Recharts entra junto com os primeiros dados de uso.
- Os cargos são somente leitura na interface.

## Ressalvas da Sprint 3

- Os quatro executivos foram avaliados com o Claude de verdade em 26/12/2026, com uma tarefa cada. É uma amostra pequena. Os testes automáticos usam respostas roteirizadas, identificadas como teste.
- Os preços dos modelos foram consultados em 26/12/2026 e precisam ser conferidos ao trocar de modelo.
- O único dado financeiro interno que o CFO consegue consultar é o custo de IA. Os externos chegaram na Sprint 6.
- As tarefas rodam dentro da API. Reiniciá-la encerra as que estão em andamento.
- Uma tarefa avulsa é relida a cada 1,5 segundo.
- Os outros 43 cargos continuam como **Previsto**.

## Ressalvas da Sprint 4

- Uma missão com o Claude de verdade foi do plano ao relatório em 26/12/2026, em duas partes: a primeira parou no teto de gasto, e a última tarefa, a revisão e o relatório foram feitos depois, a partir das entregas já registradas em um banco novo. Falta rodar uma missão inteira sem interrupção. O comando está em `tests/evaluation/test_mission.py`.
- Uma missão de três tarefas deve custar perto de US$ 1 equivalente, pela soma das partes medidas. Com o limite padrão de US$ 2 em 24 horas, cabem cerca de duas por dia.
- A avaliação mostrou que os tetos de custo por tarefa cortavam respostas longas. Eles subiram para US$ 0,60 (CFO e COO), US$ 0,75 (CEO) e US$ 0,40 (Chief of Staff).
- Só os quatro executivos podem receber tarefas em uma missão, e eles só consultavam dados da própria NEXUS até a Sprint 6.
- As missões rodam dentro da API. Se ela parar, a missão precisa ser retomada por uma pessoa.
- Só uma missão por vez fica em andamento em cada organização.
- A revisão é feita por outro agente de IA. Ela pega critérios não atendidos, mas não garante que a resposta está certa.

## Ressalvas da Sprint 5

- As 15 skills calculam e conferem dados que já estão no pedido ou nas consultas. Nenhuma busca dados fora da NEXUS; isso é feito pelas integrações. As outras 15 ficam para a Sprint 9.
- Três ainda não têm agente que as use: qualificação de leads, análise de campanhas e análise estatística.
- O uso com o Claude de verdade foi avaliado em três casos, um por agente (CFO, COO e Chief of Staff). As skills do CEO e o uso dentro de uma missão só foram testados com respostas roteirizadas.
- A conferência acha números que não estão nas fontes. Ela não percebe um número certo usado no lugar errado.
- Previsões usam métodos simples e poucos dados. Servem de ponto de partida, não de garantia.
- A tela de teste recebe e mostra JSON. Formulários próprios por skill não foram feitos.

## Ressalvas da Sprint 6

- NewsAPI e Alpha Vantage estão prontas e testadas com respostas no formato documentado, mas ainda não com uma chave real. A Alpha Vantage foi consultada só com a chave pública de demonstração. IBGE, Banco Central, Agência Brasil e Open-Meteo foram testados de verdade.
- Sem a NewsAPI, os agentes leem as últimas notícias da Agência Brasil, mas não pesquisam por assunto.
- NVD, SEC EDGAR e Dados Abertos Brasil ficam para a Sprint 9. Leitura de documentos, para a Sprint 8.
- O IBGE e o Banco Central cobrem uma lista fixa de indicadores, não a base inteira.
- O uso dentro de uma missão com o Claude de verdade ainda não foi avaliado; só tarefas avulsas, uma por executivo.
- O plano gratuito da NewsAPI e a Open-Meteo não permitem uso comercial publicado.
- Os dados coletados que não sustentam nenhuma resposta passaram a ser apagados na Sprint 10.

## Ressalvas da Sprint 7

- Salvar arquivo funciona sem configuração e foi testado de verdade. O envio ao Discord ou Slack e o e-mail foram testados só com servidores de teste, porque ainda não há webhook nem SMTP configurados.
- O uso com o Claude de verdade foi avaliado em tarefas avulsas, uma por executivo. A pausa e a retomada de uma missão só foram testadas com respostas roteirizadas.
- O aviso de pendência aparece só dentro da NEXUS.
- Não há aprovação dupla. Pagamentos, compromissos jurídicos, exclusões irreversíveis e mudanças de segurança são sempre bloqueados.
- Prazos e retomadas só são conferidos com a NEXUS aberta. Um pedido vencido nunca é aceito, mesmo antes dessa conferência.

## Ressalvas da Sprint 8

- O envio ao Langfuse foi testado só com um servidor de teste, porque não há conta configurada. O rastro e os indicadores funcionam sem ele.
- O uso de documentos e memórias com o Claude de verdade foi avaliado em tarefas avulsas, uma por agente (CFO, COO e Chief of Staff). Dentro de uma missão, só com respostas roteirizadas.
- A precisão factual não é medida, e a taxa de repetição não é exibida. Veja a [decisão 0013](architecture/decisions/0013-conhecimento-e-rastro.md).
- Apagar um documento não apaga os trechos já citados em tarefas antigas.
- Não há OCR: PDFs digitalizados são recusados.
- A página de relatórios da especificação fica para a Sprint 9, com os workflows que vão gerá-los. Hoje o relatório final fica na página de cada missão.

## Ressalvas da Sprint 9

- Com o Claude de verdade, foram avaliados 6 dos 43 agentes novos e 1 dos 8 workflows (recrutamento). Os demais foram conferidos por testes, sem IA real.
- SEC EDGAR e Dados Abertos foram testados só com respostas no formato documentado, porque faltam o e-mail de contato e a chave.
- O leitor de páginas não executa JavaScript, não confere o `robots.txt` e só usa IPv4. Páginas montadas no navegador podem vir quase vazias.
- A NVD aceita poucas consultas por minuto. Um agente que faz várias seguidas recebe recusas e diz isso no resultado.
- Os agentes de tecnologia só propõem mudanças em texto.
- O estado do sistema não mede processador, memória nem disco.
- Os relatórios são baixados só em Markdown.

## Ressalvas da Sprint 10

- Nada foi publicado. Faltam servidor, domínio e, para a empresa, uma chave da API.
- As imagens, o Compose de produção e o Caddyfile não rodaram na máquina de desenvolvimento, que não tem Docker. O que a imagem da API copia foi montado em uma pasta, com as mesmas dependências, e a API abriu a partir dela. O CI constrói e abre a composição inteira, mas ainda não rodou, porque o projeto não está no GitHub.
- O segundo fator foi testado com códigos calculados no navegador, não com um celular.
- O vídeo de demonstração não foi gravado. Há um [roteiro](demo-script.md).
- Não houve novas avaliações com o Claude de verdade. Continuam sem avaliação 37 agentes e sete workflows.
- O backup fica no mesmo servidor. A cópia para fora é manual.
- Não há alertas por e-mail quando algo falha, nem teste de invasão por outra pessoa.
- Os tempos foram medidos em um computador, com dados sintéticos, sem rede nem TLS.

## Credenciais necessárias

| Sprint | Variáveis | Observação |
|---|---|---|
| 3 | `AI_PROVIDER`, `ANTHROPIC_API_KEY` (só com `anthropic`), `AI_MODEL` | Claude no lugar da OpenAI indicada na especificação; veja a [decisão 0007](architecture/decisions/0007-claude-como-provedor.md) |
| 6 | `NEWS_API_KEY`, `ALPHA_VANTAGE_API_KEY` | Opcionais e gratuitas. As outras quatro fontes não exigem chave |
| 7 | `MESSAGE_WEBHOOK_URL`, `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` | Opcionais. Sem elas, só salvar arquivo funciona |
| 8 | `LANGFUSE_PROJECT_ID`, `LANGFUSE_SECRET_KEY` | Opcionais. A busca por significado usa um modelo local, sem chave |
| 9 | `DADOS_ABERTOS_API_KEY`, `SEC_CONTACT_EMAIL` | Opcionais e gratuitas. O e-mail vai para a SEC em cada consulta |
| 10 | `ANTHROPIC_API_KEY`, um servidor e um domínio | A demonstração pública só precisa do servidor e do domínio |
