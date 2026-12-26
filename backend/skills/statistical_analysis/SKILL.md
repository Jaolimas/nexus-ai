# Análise estatística

## Finalidade

Separar diferenças reais de variações que podem ser acaso.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Uma ou duas amostras, com 2 a 500 valores.
- O teste: nenhum, diferença ou correlação.
- A confiança, de 80 a 99%.

## Processo

1. Calcula média, mediana, desvio, quartis e valores atípicos (1,5 vez a distância entre quartis).
2. Calcula o intervalo de confiança da média pela distribuição t.
3. Diferença: teste t de Welch. Correlação: coeficiente de Pearson.

## Saída

- Descrição de cada amostra.
- Estimativa, valor p e leitura em uma frase.

## Restrições

- Não prova causa.
- Não corrige para muitas comparações feitas ao mesmo tempo.
- Supõe observações independentes.
