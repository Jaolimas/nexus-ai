# Análise de concorrentes

## Finalidade

Mostrar onde a nossa oferta perde e ganha, separando ausência de falta de informação.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Critérios de comparação.
- Por empresa: preço conhecido e uma resposta por critério.

## Processo

1. Compara cada preço com a mediana dos outros.
2. Conta critérios atendidos e desconhecidos.
3. Marca lacunas e vantagens.

## Saída

- Resumo por empresa.
- Lacunas: o que metade ou mais dos concorrentes oferece e nós não.
- Vantagens: o que só nós oferecemos.

## Restrições

- Não mede qualidade nem reputação.
- Não usa informação privada de concorrentes.
