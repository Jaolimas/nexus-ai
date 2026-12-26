# Pesquisa de mercado

## Finalidade

Dimensionar um mercado com a conta à vista, e não com um número solto.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Universo de partida e unidade.
- Recortes em porcentagem, em ordem.
- Opcionais: gasto anual por cliente, participações e histórico.

## Processo

1. Aplica cada recorte sobre o que restou.
2. Multiplica pelo gasto anual, se houver.
3. Calcula crescimento médio e concentração.

## Saída

- O que resta a cada recorte e o total alcançável.
- Valor anual, crescimento, líder e índice de concentração.

## Restrições

- Não busca dados.
- Não prevê vendas da empresa.
