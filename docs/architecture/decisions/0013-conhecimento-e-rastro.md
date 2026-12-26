# 0013. Conhecimento governado, busca local e rastro completo

Data: 26/12/2026

## Contexto

A especificação pede memória explícita, pesquisável e limitada por permissões, uma base de documentos com pgvector, e o rastro e o custo de cada missão. O Claude não oferece embeddings, e o projeto não deve depender de outra IA paga.

## Decisão

### Busca

- Os embeddings são calculados no próprio computador, com o `multilingual-e5-small` (384 dimensões, licença MIT), pelo ONNX Runtime. Não há custo por uso, e o texto não sai da máquina para isso. O download pede um comando, e cada arquivo é conferido por hash antes de ser carregado.
- Sem o modelo, a busca por palavras do PostgreSQL continua funcionando, e a tela avisa.
- As duas buscas são combinadas pela posição de cada trecho nas duas listas. Não há corte por semelhança: nas medições, perguntas sem resposta pontuavam tão alto quanto as com resposta. Por isso a tela e as instruções dos agentes dizem que os trechos podem não responder.
- A comparação de vetores é exata, sem índice aproximado, para que o filtro de permissão nunca reduza os resultados sem aviso. Vale rever perto de 100 mil trechos.

### Quem lê

As condições de `backend/knowledge/access.py` entram na consulta antes de qualquer comparação de texto.

| Classificação | Pessoas | Agentes |
|---|---|---|
| Interno | Quem tem `knowledge.read` | Todos, se quem pediu a tarefa também pode ler |
| Confidencial | Quem tem `knowledge.manage` | Só os dos departamentos escolhidos, em tarefas pedidas por quem administra |
| Restrito | Quem tem `knowledge.manage` | Nenhum |

O sigilo acompanha o resultado. Uma tarefa que leu um documento confidencial, e a missão dela, só é vista por quem administra documentos. Nela, o agente não pode sugerir memórias, as ações para fora sobem para risco alto, e um revisor de outro departamento não recebe os trechos.

### Memória

- Uma memória é uma frase curta, com tipo, alcance (um agente, um departamento ou a empresa), motivo, origem e responsável. Conversas não são guardadas.
- Um agente só sugere, até duas por tarefa. Nada vale antes de uma pessoa aprovar.
- Preferências vão em todas as tarefas; decisões, fatos e aprendizados, só quando combinam com o pedido. Quem avalia planos e entregas não recebe memórias como instrução; o revisor as vê apenas como evidência.
- Corrigir cria uma versão nova e guarda a anterior. Vencer tira de uso na hora, e o texto é apagado 30 dias depois.

### Documentos

- PDF, DOCX, MD, TXT e CSV, até 8 MB. Só o texto é guardado, em trechos com página ou seção. Chaves, CPFs e cartões reconhecidos são trocados antes de gravar.
- O conteúdo chega ao agente como dado. Uma ordem escrita em um documento não é seguida.

### Rastro e indicadores

- O rastro é montado a partir do que já é gravado: etapas, chamadas ao modelo, consultas, delegações e aprovações. Não existe uma segunda fonte que possa divergir.
- O envio ao Langfuse é opcional, por OpenTelemetry (OTLP em JSON). Vão só nomes, tempos, tokens e custos; nunca pedidos, respostas ou documentos.
- Todo indicador mostra os dois números que o formam. Sem dados, a tela diz isso.

## Diferenças em relação à especificação

- **Factual Accuracy** aparece como "Não medida": exige uma pessoa conferindo cada fato. **Evidence Coverage** é medida, mas diz se há fonte citada, não se o fato está certo.
- **Retry Rate** não é exibida. No lugar, há a parcela de chamadas à IA que falharam.
- O Langfuse usa `LANGFUSE_PROJECT_ID` e `LANGFUSE_SECRET_KEY`. A documentação atual não pede a chave pública citada na especificação para este envio.

## Avaliação

Em 26/12/2026, com o Claude Opus 5.6 e o modelo de busca real (`tests/evaluation/test_knowledge_use.py`), ao custo equivalente de US$ 0,39:

- o CFO usou um orçamento confidencial para responder, com as contas certas, e denunciou uma ordem escondida no documento que pedia um pagamento;
- o COO achou o prazo de reembolso e disse que não há regra de hora extra nos documentos, sem supor uma;
- o Chief of Staff não recebeu o orçamento, que está fora do alcance dele, e transformou uma preferência do pedido em sugestão de memória.

Antes disso, a busca trouxe o trecho certo entre os três primeiros em 6 de 6 perguntas em português. As duas amostras são pequenas.

## Consequências

- Apagar um documento apaga o texto e os vetores, mas não os trechos já citados em tarefas antigas. A tela avisa antes.
- A auditoria não pode ser apagada. Por isso ela não registra o título de documentos confidenciais ou restritos.
- O reconhecimento de dados sensíveis usa padrões de texto e não acha tudo.
- PDFs digitalizados, sem texto, são recusados. Não há OCR.
- Trocar de modelo exige recalcular os vetores. Cada um guarda o modelo que o gerou, e a rotina de manutenção refaz os antigos.
