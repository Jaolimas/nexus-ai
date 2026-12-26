# 0015. Produção, segundo fator e demonstração

Data: 26/12/2026

## Contexto

A última sprint prepara a NEXUS para sair do computador de quem a criou: proteção de produção, desempenho, publicação, backup e uma demonstração que qualquer pessoa possa abrir.

## Decisão

### Acesso

- **Segundo fator por aplicativo (TOTP)**, com dez códigos de recuperação de uso único. A chave fica cifrada no banco com uma chave derivada de `APP_SECRET_KEY`. É obrigatório em produção e opcional no computador de quem usa. Não há uma variável `ENCRYPTION_KEY` separada, como sugere o Apêndice A: um segredo a menos para guardar, com o custo de os dois serem trocados juntos.
- **Política de conteúdo com nonce.** Cada página recebe um valor novo, e só scripts com ele rodam.

### Banco

- A aplicação usa a conta `nexus_app`, que não é dona das tabelas. Ela não consegue remover a proteção da auditoria nem mudar o esquema. Migrations e backup usam a conta dona. Em produção, a API não inicia com a conta dona.

### Processos

- Com `EXECUTION_MODE=worker`, as tarefas dos agentes rodam em um processo separado da API, com o PostgreSQL como fila. Não entrou Celery nem outro serviço: o volume é pequeno, e o banco já guarda o estado.
- No computador, tudo continua em um processo só.

### Publicação

- Um servidor com Docker Compose: Caddy (TLS), interface, API, worker, PostgreSQL, Redis e backup. É a opção mais barata que mantém banco, fila e arquivos juntos. Só o Caddy abre portas, e o banco fica em uma rede sem saída para a internet.
- As imagens são fixadas por hash e rodam sem root, com o sistema de arquivos só de leitura.

### Dados

- **Retenção:** consultas a fontes e leituras que não sustentam nenhuma resposta saem depois de `RETENTION_DAYS` (90). Registros de acesso ficam seis meses. A auditoria e as evidências ficam.
- **Backup** diário, com sete cópias diárias e quatro semanais. Uma vez por semana, a cópia é restaurada em um banco temporário e conferida tabela por tabela.

### Demonstração

- `DEMO_MODE` abre uma empresa fictícia em um banco só dela, sem IA e só para leitura. O bloqueio de escrita fica em um middleware, e não em cada rota.
- A faixa "Demonstração com dados fictícios" aparece em todas as telas. A carga se recusa a gravar em um banco com uma organização real.
- Os textos são os que o Claude escreveu nas avaliações das sprints, com pedidos, pessoas e documentos inventados. Os custos por agente são os medidos. As datas foram espalhadas em dias diferentes, menos a da consulta ao IBGE, que é real.

## Alternativas

- **Vercel e serviços gerenciados:** a interface caberia bem, mas a API, o worker e o PostgreSQL com pgvector pediriam outros dois ou três provedores.
- **Kubernetes:** custo e operação sem ganho para um servidor.
- **Demonstração com IA ao vivo:** daria a qualquer visitante o poder de gastar dinheiro.

## Consequências

- Um servidor é um ponto único de falha. Se ele parar, a NEXUS para até ser restaurada.
- Trocar `APP_SECRET_KEY` encerra as sessões e invalida o segundo fator de todos.
- As imagens e o Compose não rodaram na máquina de desenvolvimento, que não tem Docker. O que cada imagem copia foi montado em uma pasta e a API abriu a partir dela; o CI constrói e abre a composição inteira.
