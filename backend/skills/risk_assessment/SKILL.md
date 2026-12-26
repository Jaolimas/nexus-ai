# Avaliação de riscos

## Finalidade

Priorizar riscos e deixar claro quais uma pessoa precisa aceitar.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Por risco: probabilidade e impacto de 1 a 5, mitigação e notas esperadas depois dela.

## Processo

1. Multiplica probabilidade por impacto.
2. Classifica: crítico a partir de 20, alto a partir de 12, médio a partir de 5. Impacto 5 é sempre ao menos alto.
3. Ignora a melhora declarada quando não há mitigação.

## Saída

- Riscos ordenados, com nível atual e residual.
- Riscos sem mitigação e os que exigem decisão humana.

## Restrições

- As notas não são medições.
- Não aceita riscos em nome da empresa.
