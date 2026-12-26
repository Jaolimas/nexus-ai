# 0001. Monólito modular com SQLAlchemy síncrono

**Decisão.** Uma única API FastAPI, com domínios separados em `backend/`, e acesso síncrono ao banco no pool de threads do FastAPI.

**Motivo.** A especificação pede evitar microsserviços prematuros. O modo assíncrono do psycopg não funciona com o event loop padrão do Windows, o ambiente de desenvolvimento atual.

**Consequência.** O número de requisições simultâneas ao banco é limitado pelo pool (20 conexões). Execuções longas de agentes não rodarão na API, e sim em um worker próprio, a partir da Sprint 4. Rotas de streaming (SSE) serão assíncronas e não devem segurar conexões do banco.
