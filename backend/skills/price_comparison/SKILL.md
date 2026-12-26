# Comparação de preços

## Finalidade

Descobrir qual proposta sai mais barata de fato, e não só no preço do pacote.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Moeda, unidades necessárias e prazo máximo opcional.
- Por proposta: preço e unidades do pacote, frete, imposto e prazo.

## Processo

1. Calcula quantos pacotes inteiros são precisos.
2. Soma mercadoria, imposto e frete.
3. Ordena pelo custo total e confere o prazo.

## Saída

- Custo total e por unidade necessária.
- A mais barata, e a mais barata dentro do prazo.
- Diferença entre a maior e a menor.

## Restrições

- Não avalia qualidade, garantia nem reputação.
- Não converte moedas.
- Não compra nem negocia.
