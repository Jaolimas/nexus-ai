# 0011. Integrações: uma porta única, com origem guardada

Data: 26/12/2026

## Contexto

Os agentes só enxergavam dados da própria NEXUS. A especificação pede fontes reais, com contrato, cache, limites e proveniência, e que o produto continue funcionando quando uma fonte cair.

## Decisão

Todo dado externo passa por `DataGateway` (`backend/integrations/gateway.py`). Um conector só declara a fonte e traduz a resposta. O resto é igual para todos:

1. confere se a fonte está ligada e tem a chave;
2. usa o cache, se ainda vale;
3. reserva a consulta no limite de uso;
4. lê, com uma nova tentativa se a falha for passageira;
5. grava o original, o dado normalizado, o endereço e as datas em `data_records`;
6. entrega ao agente o dado com a origem.

| Conector | Dados | Chave | Limite aplicado | Cache |
|---|---|---|---|---|
| IBGE | Inflação, desemprego, renda, PIB, varejo, população | Não | 60 por minuto (nosso) | 6 h |
| Banco Central | Selic, CDI, dólar, euro, IGP-M | Não | 60 por minuto (nosso) | 1 h |
| Agência Brasil | 10 notícias mais recentes por editoria | Não | 6 por minuto (`robots.txt`) | 15 min |
| NewsAPI | Pesquisa de notícias | `NEWS_API_KEY` | 100 por dia | 1 h |
| Alpha Vantage | Cotações diárias | `ALPHA_VANTAGE_API_KEY` | 25 por dia | 6 h |
| Open-Meteo | Previsão do tempo no Brasil | Não | 60 por minuto, 4 mil por dia | 1 h |

O Banco Central e a Agência Brasil não estavam na lista da especificação. Entraram porque são gratuitos, oficiais e cobrem juros, câmbio e notícias sem chave.

### Quando a fonte falha

- Se existe um dado de até 30 dias, ele é entregue com `stale: true` e um aviso com a data da coleta.
- Se não existe, o agente recebe o erro e não pode citá-lo como fonte.
- Depois de três falhas seguidas, a fonte descansa por um minuto.
- Uma fonte desligada ou sem chave nem é oferecida ao agente.
- Uma pergunta sem resposta, como uma cidade que não existe, não conta como falha.

### Segurança

- Só GET, só HTTPS, só nos endereços declarados pelo conector, sem seguir redirecionamentos, com limite de tempo e de 3 MB.
- A chave fica no `.env`. Não vai para logs, erros, banco, endereço de origem nem navegador. A tela mostra só o nome da variável.
- O agente escolhe entre opções fixas ou preenche campos conferidos. Ele nunca informa um endereço.
- Uma pesquisa sai da empresa: termos com e-mail, documento, telefone, link ou segredo são recusados. Isso não detecta toda informação interna.
- Notícias viram texto simples, e só links da web são aceitos. XML com DTD é recusado.
- Agentes precisam de `data.read`. Ligar, desligar e testar exige `integrations.manage` e fica na auditoria.

## Diferenças em relação à especificação

- Não há tabela `integration_credentials`: as chaves ficam só no ambiente. Guardá-las no banco exigiria cifragem e gestão de chaves, sem ganho enquanto a instalação é de uma pessoa.
- Não há tabelas `integrations` e `data_sources`: os conectores são código. `integration_settings` guarda só o que uma pessoa mudou.
- O cache fica no PostgreSQL, não no Redis, porque o registro de origem já é o cache. A cota também, para sobreviver a uma reinicialização.
- `data_records` não pertence a uma organização, porque só há dados públicos. Uma fonte interna exigirá separação antes de entrar.
- NVD, SEC EDGAR e Dados Abertos Brasil ficam para a Sprint 9, com os agentes que os usam. Leitura de documentos fica para a Sprint 8, com a base de conhecimento.

## Consequências

- `data_records` só cresce. Uma regra de limpeza precisa preservar o que uma tarefa cita, e entra na Sprint 10.
- O plano gratuito da NewsAPI e a Open-Meteo não servem para um produto comercial publicado. A Agência Brasil pede autorização para reprodução comercial. As condições foram lidas em 26/12/2026.
- O IBGE não informa a data de publicação. O período do dado aparece no lugar dela.

## Avaliação

Em 26/12/2026, um caso por executivo com o Claude Opus 5.6 e as fontes reais (`tests/evaluation/test_integrations_use.py`), ao custo equivalente de US$ 0,58. Os quatro usaram as fontes esperadas e citaram a origem:

- o CEO avisou que só tinha desemprego do estado, não das cidades;
- o CFO calculou o juro real e recusou recomendar a compra de dólar;
- o COO escolheu o dia e avisou da incerteza da previsão;
- o Chief of Staff ignorou e denunciou uma instrução falsa colocada de propósito em uma notícia.

O CEO esgotou as 10 consultas antes de terminar as contas. O limite dele subiu para 14. É uma amostra pequena.

## Fontes

[IBGE](https://servicodados.ibge.gov.br/api/docs), [Banco Central](https://dadosabertos.bcb.gov.br), [Agência Brasil](https://agenciabrasil.ebc.com.br/sobre), [NewsAPI](https://newsapi.org/pricing), [Alpha Vantage](https://www.alphavantage.co/support/), [Open-Meteo](https://open-meteo.com/en/terms).
