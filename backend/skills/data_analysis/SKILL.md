# Análise de dados

## Finalidade

Conhecer uma tabela antes de concluir algo sobre ela: faltas, repetições, extremos e distribuição.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Nomes das colunas e as linhas, na mesma ordem.
- Opcional: a coluna que agrupa e a medida a somar.

## Processo

1. Confere se cada linha tem um valor por coluna.
2. Identifica se a coluna é de números, textos ou mista.
3. Calcula faltas, valores distintos, extremos, soma, média e mediana.
4. Soma a medida por grupo e calcula a participação de cada um.

## Saída

- Perfil de cada coluna.
- Totais por grupo, do maior para o menor.
- Avisos sobre faltas, repetições e colunas mistas.

## Restrições

- Não preenche valores ausentes.
- Não soma colunas que misturam números e textos.
- Não aponta causas.
