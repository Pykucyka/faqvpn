"""Тонкий клиент Bot API (без фреймворка): вызовы, загрузка медиа, проверка initData."""
import asyncio
import hashlib
import hmac
import json
import logging
import time
from pathlib import Path
from urllib.parse import parse_qsl

import httpx

from . import config

log = logging.getLogger("tg")
_client: httpx.AsyncClient | None = None


class TgError(Exception):
    def __init__(self, method: str, code: int, desc: str, retry_after: int = 0):
        super().__init__(f"{method}: {desc}")
        self.code, self.desc, self.retry_after = code, desc, retry_after


def client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(30, read=70))
    return _client


def _url(method: str) -> str:
    return f"https://api.telegram.org/bot{config.BOT_TOKEN}/{method}"


async def call(method: str, token: str | None = None, **params):
    params = {k: v for k, v in params.items() if v is not None}
    r = await client().post(f"https://api.telegram.org/bot{token or config.BOT_TOKEN}/{method}", json=params)
    data = r.json()
    if not data.get("ok"):
        raise TgError(method, data.get("error_code", 0), data.get("description", ""),
                      (data.get("parameters") or {}).get("retry_after", 0))
    return data["result"]


async def call_file(method: str, field: str, path: Path, **params):
    """Отправка файла с диска (первый раз). Потом используем file_id."""
    data = {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v))
            for k, v in params.items() if v is not None}
    with open(path, "rb") as f:
        r = await client().post(_url(method), data=data, files={field: (path.name, f.read())})
    out = r.json()
    if not out.get("ok"):
        raise TgError(method, out.get("error_code", 0), out.get("description", ""),
                      (out.get("parameters") or {}).get("retry_after", 0))
    return out["result"]


async def safe(method: str, **params):
    """Вызов, который не роняет обработчик (сообщение удалено, не изменилось и т.п.)."""
    try:
        return await call(method, **params)
    except TgError as e:
        if "not modified" not in e.desc:
            log.info("%s", e)
        return None
    except (httpx.HTTPError, ValueError) as e:
        log.info("%s: %s", method, e)
        return None


def check_init_data(init_data: str, max_age: int = 86400, token: str | None = None) -> dict | None:
    token = token or config.BOT_TOKEN
    if not token:
        return None
    try:
        pairs = dict(parse_qsl(init_data, strict_parsing=True))
    except ValueError:
        return None
    got = pairs.pop("hash", None)
    if not got:
        return None
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    want = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(want, got):
        return None
    if time.time() - int(pairs.get("auth_date", 0)) > max_age:
        return None
    try:
        user = json.loads(pairs.get("user", "{}"))
    except ValueError:
        return None
    if pairs.get("start_param"):
        user["_start"] = pairs["start_param"]
    return user if user.get("id") else None


async def poll(handler) -> None:
    """Long polling, если нет публичного адреса для вебхука."""
    await safe("deleteWebhook")
    offset = 0
    while True:
        try:
            updates = await call("getUpdates", offset=offset, timeout=50,
                                 allowed_updates=["message", "callback_query", "pre_checkout_query",
                                                  "my_chat_member"])
        except TgError as e:
            await asyncio.sleep(max(e.retry_after, 5))
            continue
        except httpx.HTTPError:
            await asyncio.sleep(3)
            continue
        for u in updates:
            offset = u["update_id"] + 1
            asyncio.create_task(handler(u))
