# Previsão de demanda

## Finalidade

Dizer quanto deve sair nos próximos períodos para planejar compras e capacidade.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Item e unidades por período, do mais antigo ao mais recente.
- Opcional: duração do ciclo sazonal.
- Quantos períodos prever, até 24.

## Processo

1. Compara os métodos no próprio histórico, incluindo repetir o ciclo anterior quando há dois ciclos.
2. Projeta com o que menos errou.
3. Impede demanda negativa e sinaliza períodos sem saída.

## Saída

- Unidades previstas, com faixa.
- Erro de cada método comparado.

## Restrições

- Não considera promoções, preço nem concorrência.
- Não distingue falta de procura de falta de estoque.
