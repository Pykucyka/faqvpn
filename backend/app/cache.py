"""Опциональный Redis. Если задан REDIS_URL — используется он (быстрый общий кэш и счётчики),
иначе всё работает в памяти процесса. Приложение одинаково функционально с Redis и без него."""
import time

from . import config

_redis = None
_mem: dict = {}


async def _client():
    global _redis
    if not config.REDIS_URL:
        return None
    if _redis is None:
        import redis.asyncio as aioredis
        _redis = aioredis.from_url(config.REDIS_URL, encoding="utf-8", decode_responses=True)
    return _redis


async def ping() -> bool:
    try:
        c = await _client()
        if c:
            await c.ping()
            return True
    except Exception:  # noqa: BLE001
        return False
    return False


async def hit(key: str, window: int, limit: int) -> bool:
    """Счётчик частоты: True — лимит превышен. Общий для всех воркеров при Redis."""
    c = await _client()
    if c:
        try:
            n = await c.incr(key)
            if n == 1:
                await c.expire(key, window)
            return n > limit
        except Exception:  # noqa: BLE001
            pass
    now = time.time()
    hits = [t for t in _mem.get(key, []) if now - t < window] + [now]
    _mem[key] = hits
    return len(hits) > limit


async def get(key: str):
    c = await _client()
    if c:
        try:
            return await c.get(key)
        except Exception:  # noqa: BLE001
            pass
    v = _mem.get("c:" + key)
    return v[1] if v and v[0] > time.time() else None


async def set(key: str, value: str, ttl: int) -> None:  # noqa: A003
    c = await _client()
    if c:
        try:
            await c.set(key, value, ex=ttl)
            return
        except Exception:  # noqa: BLE001
            pass
    _mem["c:" + key] = (time.time() + ttl, value)
