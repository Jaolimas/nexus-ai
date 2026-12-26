# Redação comercial

## Finalidade

Impedir que um texto comercial saia com número inventado, promessa sem prova ou fora do tamanho.

## Entradas

- De onde vieram os dados: `pedido` ou o código de uma consulta, como `R1`.
- Termos desejados e proibidos.
- Por peça: canal e texto.

## Processo

1. Conta caracteres e compara com o canal.
2. Procura números que as fontes não trazem.
3. Procura promessas absolutas e termos proibidos.

## Saída

- Situação de cada peça.
- Lista do que corrigir.

## Restrições

- Não escreve o texto.
- Não publica nada.
