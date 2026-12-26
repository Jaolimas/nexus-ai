# Pesquisa de palavras-chave

## Finalidade

Escolher por quais termos começar, sem inventar volume de busca.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Por termo: intenção, relevância de 0 a 10 e, se houver fonte, volume e dificuldade.

## Processo

1. Remove repetidos, sem considerar acentos.
2. Calcula a prioridade.
3. Agrupa por intenção.

## Saída

- Termos em ordem de prioridade.
- Grupos por intenção.
- Quantos não têm volume conhecido.

## Restrições

- Não consulta volume de busca.
- Não garante posição.
