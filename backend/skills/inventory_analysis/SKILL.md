# Análise de estoque

## Finalidade

Evitar falta e excesso de estoque.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Moeda e dias que cada compra deve cobrir.
- Por item: em mãos, já pedido, custo, demanda por dia, prazo de entrega e dias de segurança.

## Processo

1. Calcula o ponto de pedido: demanda vezes prazo mais segurança.
2. Compara com o que há em mãos e a caminho.
3. Sugere a compra para voltar à cobertura desejada.
4. Classifica os itens por valor consumido (A até 80%, B até 95%, C o restante).

## Saída

- Situação, cobertura e compra sugerida por item.
- Valor em estoque e total das compras sugeridas.

## Restrições

- Supõe demanda constante.
- Não considera lote mínimo, desconto nem validade.
- Não faz pedidos a fornecedores.
