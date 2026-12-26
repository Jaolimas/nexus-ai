# Pesquisa em fontes

## Finalidade

Transformar consultas soltas em uma pesquisa que diz o que foi confirmado e o que falta.

## Entradas

- Data de referência e idade máxima aceitável, em dias.
- As perguntas da pesquisa.
- Por achado: a pergunta que responde, o trecho copiado, o veículo, a data e a fonte.

## Processo

1. Confere se o trecho está na fonte.
2. Calcula a idade de cada achado.
3. Conta veículos diferentes por pergunta.

## Saída

- Cobertura de cada pergunta: nenhuma, um veículo ou vários.
- Achados com data, idade e verificação.
- O que rever e o que ficou sem resposta.

## Restrições

- Não busca na web: organiza o que as consultas trouxeram.
- Não avalia se a fonte está certa.
