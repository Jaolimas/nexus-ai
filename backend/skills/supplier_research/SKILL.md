# Pesquisa de fornecedores

## Finalidade

Escolher com quem negociar, com critérios iguais para todos.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Exigências obrigatórias.
- Pesos de preço, entrega e pagamento.
- Por fornecedor: o que ele declarou.

## Processo

1. Compara cada valor com o melhor do grupo.
2. Aplica os pesos sobre o que se conhece.
3. Exclui quem falha e separa quem precisa confirmar.

## Saída

- Situação e pontuação de cada um.
- O melhor entre os elegíveis.

## Restrições

- Não busca fornecedores.
- Não compra nem assume compromisso.
