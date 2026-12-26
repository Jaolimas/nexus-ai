from redis import Redis
from redis.exceptions import RedisError

from backend.core.errors import ServiceUnavailable, TooManyAttempts

# INCR e EXPIRE em um único passo: uma queda entre os dois criaria um bloqueio eterno.
_HIT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return {count, redis.call('TTL', KEYS[1])}
"""


class RateLimiter:
    """Janela fixa. Se o Redis estiver fora, recusa em vez de liberar sem limite."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    def hit(self, key: str, *, limit: int, window_seconds: int) -> None:
        try:
            count, ttl = self._redis.eval(_HIT, 1, f"ratelimit:{key}", str(window_seconds))
        except RedisError as error:
            raise ServiceUnavailable(
                "O controle de acesso está indisponível. Tente novamente em instantes."
            ) from error
        if int(count) > limit:
            retry_after = max(int(ttl), 1)
            minutes = -(-retry_after // 60)
            unit = "minuto" if minutes == 1 else "minutos"
            raise TooManyAttempts(
                f"Muitas tentativas. Tente novamente em {minutes} {unit}.",
                headers={"Retry-After": str(retry_after)},
            )

    def clear(self, key: str) -> None:
        try:
            self._redis.delete(f"ratelimit:{key}")
        except RedisError:
            return  # A chave expira sozinha; não vale falhar um login já válido.
