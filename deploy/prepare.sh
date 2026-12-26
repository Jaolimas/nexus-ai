#!/bin/sh
# Roda uma vez a cada versão, com a conta dona das tabelas, antes de a API abrir.
set -eu
alembic upgrade head
python -m backend.cli grant-app-role
python -m backend.cli sync-catalog
if [ "${DEMO_MODE:-false}" = "true" ]; then
  python -m backend.cli seed-demo
fi
