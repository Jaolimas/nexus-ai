# Detecção de tendências

## Finalidade

Separar uma mudança real de uma oscilação pequena.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Por tópico: de 4 a 36 valores, do mais antigo ao mais novo.
- Variação mínima e volume mínimo.

## Processo

1. Compara a média da metade recente com a da mais antiga.
2. Classifica pela variação.
3. Deixa sem classe o que tem volume baixo.

## Saída

- Direção, médias e variação de cada tópico.
- Quantos passos foram de alta.

## Restrições

- Não explica a causa.
- Não prevê o futuro.
