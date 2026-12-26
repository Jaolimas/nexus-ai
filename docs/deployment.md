# Publicar

Este guia coloca a NEXUS em um servidor, com HTTPS. Há dois usos:

- **Demonstração pública:** empresa fictícia, só leitura, sem IA e sem custo de API. É a opção para o portfólio.
- **Empresa:** a sua, com agentes trabalhando. Precisa de uma chave da API do Claude, cobrada à parte da assinatura. O login do Claude Code é recusado em produção.

Não use o mesmo servidor e o mesmo banco para os dois.

> A composição rodou no CI em 26/12/2026, com HTTPS, backup e restauração, mas ainda não em um servidor definitivo. O CI a constrói e abre a cada mudança enviada ao GitHub. Confira se ele passou antes do primeiro deploy.

## Antes de começar

- Um servidor Linux com 2 GB de memória para a demonstração ou 4 GB para a empresa, e 20 GB de disco. São estimativas: meça o uso no seu.
- [Docker Engine](https://docs.docker.com/engine/install/) com o Compose.
- Um domínio com um registro `A` apontando para o endereço do servidor.
- As portas 80 e 443 abertas. Nenhuma outra, além do SSH.

## Primeira vez

No servidor, dentro da pasta do projeto:

```sh
# Demonstração
python3 scripts/production_env.py demo.exemplo.com --demo

# Empresa
python3 scripts/production_env.py nexus.exemplo.com
```

O comando cria `deploy/.env` e `deploy/app.env` com segredos novos, sem mostrá-los. Ele nunca troca arquivos que já existem.

Para a empresa, abra `deploy/app.env` e preencha `ANTHROPIC_API_KEY`. Defina também um limite de gasto no Console da Anthropic. As outras variáveis estão em `.env.example`.

**Guarde uma cópia de `APP_SECRET_KEY` fora do servidor**, em um gerenciador de senhas. Sem ela, um backup restaurado perde o segundo fator de todos.

```sh
docker compose -f deploy/docker-compose.yml up -d --build
```

O Caddy pede o certificado sozinho na primeira visita. O serviço `prepare` cria as tabelas e a conta limitada do banco antes de a API abrir.

### Conta da empresa

```sh
docker compose -f deploy/docker-compose.yml exec api python -m backend.cli create-owner
```

Entre no site e ligue o segundo fator, que é obrigatório. Guarde os códigos de recuperação.

Para a busca por significado nos documentos, uma vez:

```sh
docker compose -f deploy/docker-compose.yml exec api python -m backend.cli download-search-model
```

## Atualizar

```sh
docker compose -f deploy/docker-compose.yml run --rm backup run
git pull
docker compose -f deploy/docker-compose.yml up -d --build
```

O primeiro comando é só para a empresa. As tarefas em andamento têm um minuto para terminar; o que sobrar é retomado.

Para voltar atrás, use a versão anterior do código. Se a nova trouxe migrations, restaure também o backup feito antes dela, como em [operação](operations.md#restaurar).

## Conferir

- `https://SEU-DOMINIO/login` abre com cadeado.
- `docker compose -f deploy/docker-compose.yml ps` mostra os serviços como `healthy` ou `running`, e `prepare` como encerrado com código 0.
- Em **Sistema**, todos os componentes aparecem disponíveis.
- `curl -I https://SEU-DOMINIO/login` mostra `strict-transport-security` e `content-security-policy`.

## O que cada serviço recebe

| Serviço | Rede | Segredos |
|---|---|---|
| caddy | Internet | Nenhum |
| web | Interna | Nenhum |
| api, worker | Interna, com saída para o Claude e as fontes | `app.env`, conta limitada do banco, Redis |
| prepare | Só o banco | Os mesmos e a conta dona do banco |
| backup | Só o banco | Conta dona do banco |
| postgres, redis | Só o banco | A própria senha |
