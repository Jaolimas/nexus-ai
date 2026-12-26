# Análise orçamentária

## Finalidade

Encontrar onde o orçamento saiu do plano e quanto isso muda o resultado.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Moeda e tolerância, em porcentagem.
- Por categoria: tipo (despesa ou receita), planejado e realizado.

## Processo

1. Recusa categorias repetidas.
2. Calcula o desvio em valor e em porcentagem.
3. Classifica: gastar menos e receber mais são favoráveis.
4. Ordena os desvios ruins pelo valor.

## Saída

- Desvio e situação de cada linha.
- Totais de despesa, receita e resultado.
- Categorias que pedem atenção.

## Restrições

- Não explica a causa do desvio.
- Não remaneja nem aprova verbas.
