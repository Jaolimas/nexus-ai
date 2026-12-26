# Análise de campanhas

## Finalidade

Saber quais campanhas trazem resultado e quais ainda não permitem conclusão.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Moeda.
- Por campanha: custo, impressões, cliques, conversões e receita, se medida.

## Processo

1. Recusa contagens impossíveis, como mais cliques que impressões.
2. Calcula as taxas de cada campanha e do conjunto.
3. Compara só as que têm ao menos 10 conversões.

## Saída

- Indicadores por campanha e no total.
- Menor custo por conversão entre as comparáveis.
- Campanhas que gastaram sem converter.

## Restrições

- Não corrige a atribuição da plataforma.
- Não altera nem publica campanhas.
