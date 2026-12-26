# Estratégia comercial

## Finalidade

Traduzir uma meta de receita em trabalho por etapa do funil.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Etapas do funil com quantidades.
- Meta de receita e valor médio por venda.

## Processo

1. Calcula a conversão entre as etapas.
2. Acha a menor.
3. Projeta quantos são necessários em cada etapa para a meta.

## Saída

- Conversão por etapa e total.
- Etapa mais fraca.
- Clientes e contatos necessários.

## Restrições

- Supõe conversões constantes.
- Não define preço nem desconto.
