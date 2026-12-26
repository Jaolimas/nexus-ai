# 0004. Ambiente local sem Docker

**Conflito.** A especificação usa Docker Compose, mas a máquina de desenvolvimento não tem Docker nem WSL.

**Decisão.** Manter o Compose como referência e oferecer uma alternativa: binários reais do PostgreSQL 18 com pgvector (pacote `pixeltable-pgserver`) e o emulador `fakeredis`. Ambos ficam em um grupo de dependências separado, que não vai para produção.

**Consequência.** O banco é o mesmo produto nos dois modos. O Redis não é, por isso a interface o identifica como emulador, a configuração de produção o recusa e o CI testa com o Redis do Compose.
