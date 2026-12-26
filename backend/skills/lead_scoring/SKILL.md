# Qualificação de leads

## Finalidade

Escolher por quem começar, com critérios explícitos.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Critérios e pesos.
- Por lead: uma nota de 0 a 10 por critério, ou nulo.

## Processo

1. Calcula a média ponderada do que se sabe, de 0 a 100.
2. Mede quanto do peso tem informação.
3. Classifica: quente a partir de 70, morno a partir de 40.
4. Deixa sem classe quem tem menos da metade do peso conhecida.

## Saída

- Posição, pontuação e classe.
- Ponto forte, ponto fraco e o que falta saber.

## Restrições

- Não é uma probabilidade de compra.
- Não busca dados pessoais nem contata ninguém.
- Não use critérios discriminatórios.
