# 0002. Sessões opacas no servidor, em vez de JWT

**Decisão.** O login gera um token aleatório, entregue em cookie HttpOnly. O banco guarda apenas o HMAC dele.

**Motivo.** Quem acessa a NEXUS aprova ações externas. Desativar uma conta, sair ou trocar a senha precisa valer na requisição seguinte, o que um JWT autossuficiente não garante.

**Consequência.** Uma consulta indexada por requisição. Trocar `APP_SECRET_KEY` encerra todas as sessões.
