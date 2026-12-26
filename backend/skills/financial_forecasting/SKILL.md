# Projeção financeira

## Finalidade

Estimar os próximos períodos sem esconder a incerteza.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Moeda e histórico, do mais antigo ao mais recente.
- Quantos períodos projetar, até 24.
- Opcional: cenários com crescimento por período.

## Processo

1. Testa último valor, média dos três últimos e tendência linear em cada ponto do histórico, usando só o que veio antes.
2. Escolhe o método com menor erro médio.
3. Projeta e aplica o erro como faixa.
4. Calcula os cenários por crescimento composto.

## Saída

- Projeção com faixa e total.
- Método escolhido e seu erro.
- Valores de cada cenário.

## Restrições

- Não prevê mudanças que o histórico não mostra.
- Não estima sazonalidade.
- Não serve como recomendação de investimento.
