# Modelagem financeira

## Finalidade

Mostrar se um plano se paga e quando o caixa fica mais apertado.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Moeda e caixa inicial.
- Por período: receita, custos variáveis, custos fixos e investimento.
- Opcional: taxa de desconto por período.

## Processo

1. Calcula margem de contribuição e resultado de cada período.
2. Acumula o caixa e localiza o ponto mais baixo.
3. Calcula a receita de equilíbrio e o período em que o plano se paga.
4. Desconta os fluxos quando há taxa.

## Saída

- Indicadores por período e totais.
- Menor caixa e quando ele ocorre.
- Período de retorno e valor presente líquido.

## Restrições

- Não inventa dados ausentes.
- Não calcula impostos nem prazos de recebimento.
- Não executa pagamentos nem altera registros.
