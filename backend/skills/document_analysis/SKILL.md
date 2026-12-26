# Análise de documentos

## Finalidade

Achar o que importa em um texto longo sem reescrevê-lo.

## Entradas

- As fontes a ler: `pedido` ou o código de uma consulta.
- Opcional: termos a procurar.

## Processo

1. Lê o texto da fonte no registro da tarefa.
2. Extrai datas, valores, porcentagens, e-mails, links e CNPJs com dígito válido.
3. Conta CPFs válidos, sem repeti-los.
4. Separa frases que falam de prazo, multa, obrigação ou vigência.

## Saída

- Dados extraídos de cada documento.
- Trechos em que cada termo aparece.

## Restrições

- Trabalha por padrões de texto e pode deixar algo passar.
- Não é análise jurídica.
- Não abre arquivos nem links.
