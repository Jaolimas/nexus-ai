# Controle de qualidade

## Finalidade

Decidir uma liberação por evidência, e não por impressão.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Requisitos.
- Por teste: requisitos cobertos, prioridade e resultado.

## Processo

1. Liga testes a requisitos.
2. Calcula cobertura, execução e aprovação.
3. Aplica a regra de liberação.

## Saída

- Decisão: pronto, não pronto ou sem evidência suficiente.
- Requisitos sem teste, falhas e pendências.

## Restrições

- Não executa testes.
- Não substitui a decisão de quem responde pela entrega.
