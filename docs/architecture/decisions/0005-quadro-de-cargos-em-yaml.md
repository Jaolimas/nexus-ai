# 0005. O quadro de cargos é um arquivo versionado

**Decisão.** Os 10 departamentos, os 47 cargos e a hierarquia ficam em `database/seeds/organization.yaml`. `sync-catalog` aplica o arquivo ao banco: cria o que falta e corrige o que mudou. Ele roda a cada `npm run dev` e na criação da organização.

**Motivo.** O quadro muda junto com o código dos agentes e precisa de revisão e histórico. Dentro de uma migration, cada mudança de texto exigiria outra migration.

**Consequências.**

- Nome, missão, nível e hierarquia editados direto no banco são sobrescritos. A situação do cargo nunca é.
- Um cargo retirado do arquivo continua no banco, porque a auditoria pode se referir a ele.
- Um arquivo com código repetido, superior inexistente ou ciclo na hierarquia é recusado.
- Em produção, `python -m backend.cli sync-catalog` deve rodar depois das migrations.

**Cargo não é agente.** Todo cargo nasce como `planned` (Previsto). Ele só passa a `active` quando tiver instruções, ferramentas e limites testados, a partir da Sprint 3. Assim a interface pode mostrar a empresa inteira sem sugerir que alguém já trabalha.

**Interpretação da especificação.** O Financeiro não tem um diretor próprio: `FIN-001` a `FIN-005` respondem ao CFO, que pertence ao Executivo. Por isso a liderança de um departamento pode ser de outro.
