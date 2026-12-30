"""Лицензии FAQ VPN.

Клиент (каждая установка): раз в 12 часов сверяет ключ с сервером лицензий. Ответ подписан Ed25519 —
подделать его без закрытого ключа нельзя. Без лицензии работает тариф «Старт»: до FREE_LIMIT активных клиентов,
сверх него не принимаются только НОВЫЕ клиенты (старые продлеваются, оплаченное выдаётся всегда).
Если сервер лицензий недоступен — последний подписанный ответ действует ещё 7 дней.

Сервер (LICENSE_SERVER=1, демо-бот): продаёт лицензии в Mini App, выдаёт ключи, отвечает на проверки.
"""
import base64
import json
import logging
import os
import secrets
import time

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from . import __version__, config, db

log = logging.getLogger("license")

PUBLIC_KEY = "MSto8teuAnXbNNvdicq9Qjo7/GUOaV/XlO6VZat2k+o="
LICENSE_URL = os.getenv("LICENSE_URL", "https://xd.yurichvipien.com/api/license/check")
SERVER = os.getenv("LICENSE_SERVER") == "1"
FREE_LIMIT = 50
GRACE = 7 * 86400
DAY = 86400

# Цены (₽). «Навсегда» со стартовой скидкой до конца января 2027.
FREE_PLAN = {"title": "Старт", "days": 0, "price": 0, "limit": FREE_LIMIT, "note": "Бесплатно до 50 клиентов"}
PLANS = {
    "month": {"title": "Pro · месяц", "days": 30, "price": 990, "note": "Безлимит клиентов и все обновления"},
    "year": {"title": "Pro · год", "days": 365, "price": 7900, "note": "≈ 658 ₽ в месяц — выгода 33%"},
    "lifetime": {"title": "Навсегда", "days": 0, "price": 19900, "early": 14900, "early_until": 1801429200,
                 "note": "Одна оплата, обновления навсегда"},
}


def plan_price(plan: str) -> int:
    p = PLANS[plan]
    return p["early"] if p.get("early") and time.time() < p["early_until"] else p["price"]


def public_plans() -> list[dict]:
    out = []
    for k, p in PLANS.items():
        price = plan_price(k)
        out.append({"id": k, "title": p["title"], "days": p["days"], "price": price, "old_price": p["price"] if price != p["price"] else 0,
                    "note": p["note"], "early_until": p.get("early_until", 0) if price != p["price"] else 0})
    return out


# ---------- подпись ----------
def _canon(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def verify(token: dict) -> dict | None:
    try:
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(PUBLIC_KEY))
        key.verify(base64.b64decode(token["sig"]), _canon(token["data"]))
        return token["data"]
    except (InvalidSignature, KeyError, ValueError, TypeError):
        return None


def _private_key():
    path = os.getenv("LICENSE_PRIVATE_KEY_FILE", "")
    if not path:
        raise RuntimeError("LICENSE_PRIVATE_KEY_FILE не задан")
    with open(path, "rb") as f:
        return serialization.load_pem_private_key(f.read(), password=None)


def sign(data: dict) -> dict:
    return {"data": data, "sig": base64.b64encode(_private_key().sign(_canon(data))).decode()}


# ---------- клиент ----------
async def key() -> str:
    return (await db.kv_get("license_key", "")) or os.getenv("LICENSE_KEY", "")


async def active_clients() -> int:
    return await db.val("SELECT COUNT(DISTINCT user_id) FROM subs WHERE expire_at>?", db.now()) or 0


async def status() -> dict:
    """Что сейчас действует: plan free|month|year|lifetime, valid, expires_at, limit, reason."""
    if SERVER:
        return {"plan": "lifetime", "valid": True, "expires_at": 0, "limit": 0, "key": "сервер лицензий", "reason": ""}
    k = await key()
    cached = await db.kv_get("license_token")
    data = verify(cached) if cached else None
    now = db.now()
    base = {"plan": "free", "valid": False, "expires_at": 0, "limit": FREE_LIMIT, "key": k[:6] + "…" if k else "",
            "reason": "" if not k else (await db.kv_get("license_reason", ""))}
    my_bot = (await db.kv_get("bot_me", {})).get("id", 0)
    if not k or not data or data.get("key") != k or data.get("valid_until", 0) < now or data.get("bot_id") != my_bot:
        return base
    if not data.get("valid") or (data.get("expires_at") and data["expires_at"] < now):
        return {**base, "reason": data.get("reason") or "лицензия закончилась"}
    lim = data.get("limit", 0)
    return {"plan": data["plan"], "valid": lim == 0, "expires_at": data.get("expires_at", 0), "limit": lim, "key": base["key"],
            "reason": ""}


async def check(force: bool = False) -> dict:
    """Сверка с сервером лицензий. Ошибка сети — не страшно: действует последний подписанный ответ."""
    k = await key()
    if SERVER or not k:
        return await status()
    last = await db.kv_get("license_checked_at", 0)
    if not force and db.now() - last < 12 * 3600:
        return await status()
    me = await db.kv_get("bot_me", {})
    body = {"key": k, "bot_id": me.get("id", 0), "bot_username": me.get("username", ""), "version": __version__,
            "domain": config.PUBLIC_URL, "clients": await active_clients()}
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as c:
            r = await c.post(LICENSE_URL, json=body)
        token = r.json()
        data = verify(token)
        if data and data.get("key") == k:
            await db.kv_set("license_token", token)
            await db.kv_set("license_reason", data.get("reason", ""))
        else:
            log.warning("license server answer is not signed properly")
    except (httpx.HTTPError, ValueError) as e:
        log.info("license check failed: %s", e)
    await db.kv_set("license_checked_at", db.now())
    return await status()


async def can_accept_new_client() -> bool:
    st = await status()
    if st["valid"]:   # Pro без лимита
        return True
    return await active_clients() < (st.get("limit") or FREE_LIMIT)


async def loop() -> None:
    import asyncio
    await asyncio.sleep(20)
    while True:
        try:
            await check()
        except Exception:  # noqa: BLE001
            log.exception("license loop")
        await asyncio.sleep(3600)


# ---------- сервер ----------
async def issue_free(owner_id: int) -> dict:
    """Бесплатный ключ (тариф free, лимит 50). Один на владельца — повторный запрос вернёт тот же."""
    cur = await db.one("SELECT * FROM licenses WHERE owner_id=? AND status='active' ORDER BY (plan!='free'), created_at DESC LIMIT 1", owner_id)
    if cur:
        return cur
    k = new_key()
    await db.run("INSERT INTO licenses(key,plan,owner_id,expires_at,status,created_at,note) VALUES(?,?,?,?,?,?,?)",
                 k, "free", owner_id, 0, "active", db.now(), "бесплатный")
    await db.log("license", f"бесплатный ключ {k}", owner_id)
    return await db.one("SELECT * FROM licenses WHERE key=?", k)


def new_key() -> str:
    raw = secrets.token_hex(10).upper()
    return "FAQ-" + "-".join(raw[i:i + 5] for i in range(0, 20, 5))


async def issue(owner_id: int, plan: str, payment_id: int | None = None, note: str = "") -> dict:
    """Выдать или продлить лицензию владельцу. Повторная покупка продлевает его действующий ключ."""
    p = PLANS[plan]
    now = db.now()
    cur = await db.one("SELECT * FROM licenses WHERE owner_id=? AND status='active' ORDER BY (expires_at=0) DESC, "
                       "expires_at DESC LIMIT 1", owner_id)
    if cur and cur["expires_at"] == 0:
        return cur  # уже «навсегда»
    if cur:
        exp = 0 if p["days"] == 0 else max(cur["expires_at"], now) + p["days"] * DAY
        await db.run("UPDATE licenses SET plan=?, expires_at=? WHERE key=?", plan if p["days"] == 0 or cur["plan"] != "lifetime"
                     else cur["plan"], exp, cur["key"])
        await db.log("license", f"продлена {cur['key']} → {plan}", owner_id)
        return await db.one("SELECT * FROM licenses WHERE key=?", cur["key"])
    k = new_key()
    exp = 0 if p["days"] == 0 else now + p["days"] * DAY
    await db.run("INSERT INTO licenses(key,plan,owner_id,expires_at,status,created_at,payment_id,note) VALUES(?,?,?,?,?,?,?,?)",
                 k, plan, owner_id, exp, "active", now, payment_id, note[:200])
    await db.log("license", f"выдана {k} ({plan})", owner_id)
    return await db.one("SELECT * FROM licenses WHERE key=?", k)


async def answer(body: dict) -> dict:
    """Ответ на проверку ключа установкой: подписанный, с привязкой к боту при первой проверке."""
    k = str(body.get("key", "")).strip().upper()
    bot_id = int(body.get("bot_id") or 0)
    lic = await db.one("SELECT * FROM licenses WHERE key=?", k)
    now = db.now()
    data = {"key": k, "valid": False, "plan": "free", "expires_at": 0, "limit": FREE_LIMIT, "bot_id": bot_id, "valid_until": now + GRACE, "reason": ""}
    if not lic:
        data["reason"] = "ключ не найден"
    elif not bot_id:
        data["reason"] = "не указан бот — проверка ключа идёт из установленного бота"
    elif lic["status"] != "active":
        data["reason"] = "ключ отозван"
    elif lic["bot_id"] and lic["bot_id"] != bot_id:
        data["reason"] = "ключ уже привязан к другому боту — напиши в поддержку, чтобы перенести"
    else:
        if not lic["bot_id"]:
            await db.run("UPDATE licenses SET bot_id=?, bot_username=? WHERE key=?", bot_id, str(body.get("bot_username", ""))[:64], k)
        expired = lic["expires_at"] and lic["expires_at"] < now
        is_free = lic["plan"] == "free"
        data.update(valid=(not expired) or is_free, plan=lic["plan"], expires_at=lic["expires_at"],
                    limit=FREE_LIMIT if is_free else 0,
                    reason="лицензия закончилась — продли её" if expired and not is_free else "")
    if lic:
        await db.run("UPDATE licenses SET last_check=?, version=?, domain=?, clients=? WHERE key=?", now,
                     str(body.get("version", ""))[:16], str(body.get("domain", ""))[:120], int(body.get("clients") or 0), k)
    return sign(data)


def _plan_title(plan: str) -> str:
    return (PLANS.get(plan) or FREE_PLAN)["title"]


def install_text(lic: dict) -> str:
    exp = "навсегда" if not lic["expires_at"] else time.strftime("до %d.%m.%Y", time.localtime(lic["expires_at"]))
    return (f"🔑 <b>Твой ключ FAQ VPN</b> — {_plan_title(lic['plan'])}{'' if lic['plan']=='free' else ', ' + exp}\n\n<code>{lic['key']}</code>\n\n"
            "<b>Новая установка</b> — на сервере с Ubuntu:\n"
            "<code>curl -fsSL https://raw.githubusercontent.com/Pykucyka/faqvpn/main/install.sh | sudo bash</code>\n"
            "Мастер спросит ключ — вставь его.\n\n"
            "<b>Уже стоит</b> — в своём боте: /admin → Ещё → Система → Лицензия → вставь ключ.\n\n"
            "Ключ привязывается к одному боту при первой проверке.")


DIST_DIR = os.getenv("DIST_DIR", str(config.DATA_DIR / "dist"))


async def key_can_download(key: str) -> bool:
    """Можно ли этому ключу качать сборку: активен, бесплатный или не истёкший Pro."""
    lic = await db.one("SELECT * FROM licenses WHERE key=?", key.strip().upper())
    if not lic or lic["status"] != "active":
        return False
    if lic["plan"] == "free" or lic["expires_at"] == 0:
        return True
    return lic["expires_at"] > db.now()
