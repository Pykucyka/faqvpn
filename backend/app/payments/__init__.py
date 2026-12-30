"""Кассы. Каждая: create() → ссылка или инвойс; подтверждение — вебхуком (routes/hooks.py)."""
import hashlib
import hmac
import json
import uuid

import httpx

from .. import config, db, settings, tg

METHODS = {
    "stars": {"title": "Telegram Stars", "fields": []},
    "cryptobot": {"title": "Crypto Bot (USDT, TON…)", "fields": ["token"]},
    "yookassa": {"title": "ЮKassa (карты, СБП)", "fields": ["shop_id", "secret"]},
    "demo": {"title": "Тестовая оплата", "fields": []},
}
DEFAULT = {"stars": {"enabled": True}, "demo": {"enabled": config.DEMO_MODE}}


class PayError(Exception):
    pass


async def conf() -> dict:
    return {**DEFAULT, **(await db.kv_get("payments", {}))}


async def enabled() -> list[dict]:
    c = await conf()
    return [{"id": k, "title": v["title"]} for k, v in METHODS.items() if c.get(k, {}).get("enabled")]


async def bot_username() -> str:
    me = await db.kv_get("bot_me", {})
    return me.get("username", "")


async def create(method: str, payment_id: int, amount: int, title: str, force: bool = False) -> dict:
    """force — для лицензий на сервере лицензий: Stars работают без настройки кассы."""
    c = (await conf()).get(method, {})
    if not c.get("enabled") and not (force and method == "stars"):
        raise PayError("способ оплаты выключен")
    if method == "stars":
        s = await settings.get()
        stars = max(1, round(amount / float(s["stars_rate"])))
        link = await tg.call("createInvoiceLink", title=title[:32], description=title[:255],
                             payload=f"pay:{payment_id}", currency="XTR", prices=[{"label": title[:32], "amount": stars}])
        return {"invoice": link, "stars": stars}
    if method == "cryptobot":
        async with httpx.AsyncClient(timeout=15) as cl:
            r = await cl.post("https://pay.crypt.bot/api/createInvoice", headers={"Crypto-Pay-API-Token": c["token"]},
                              json={"currency_type": "fiat", "fiat": "RUB", "amount": str(amount),
                                    "description": title, "payload": str(payment_id), "expires_in": 3600})
        data = r.json()
        if not data.get("ok"):
            raise PayError(f"Crypto Bot: {data.get('error')}")
        res = data["result"]
        await db.run("UPDATE payments SET ext_id=? WHERE id=?", str(res["invoice_id"]), payment_id)
        return {"url": res.get("mini_app_invoice_url") or res["bot_invoice_url"]}
    if method == "yookassa":
        bot = await bot_username()
        async with httpx.AsyncClient(timeout=15) as cl:
            r = await cl.post("https://api.yookassa.ru/v3/payments", auth=(c["shop_id"], c["secret"]),
                              headers={"Idempotence-Key": uuid.uuid4().hex},
                              json={"amount": {"value": f"{amount}.00", "currency": "RUB"}, "capture": True,
                                    "confirmation": {"type": "redirect", "return_url": f"https://t.me/{bot}"},
                                    "description": title[:128], "metadata": {"pid": payment_id}})
        if r.status_code >= 400:
            raise PayError(f"ЮKassa: {r.text[:200]}")
        res = r.json()
        await db.run("UPDATE payments SET ext_id=? WHERE id=?", res["id"], payment_id)
        return {"url": res["confirmation"]["confirmation_url"]}
    if method == "demo":
        return {"demo": True}
    raise PayError("неизвестный способ")


def cryptobot_signature_ok(token: str, body: bytes, sig: str) -> bool:
    key = hashlib.sha256(token.encode()).digest()
    return hmac.compare_digest(hmac.new(key, body, hashlib.sha256).hexdigest(), sig or "")


async def yookassa_status(payment_ext_id: str) -> dict:
    c = (await conf()).get("yookassa", {})
    async with httpx.AsyncClient(timeout=15) as cl:
        r = await cl.get(f"https://api.yookassa.ru/v3/payments/{payment_ext_id}", auth=(c["shop_id"], c["secret"]))
    return r.json() if r.status_code < 400 else {}


def mask(c: dict) -> dict:
    """Для админки в демо-режиме и для отдачи на фронт: секреты не показываем целиком."""
    out = json.loads(json.dumps(c))
    for m in out.values():
        for k in ("token", "secret"):
            if m.get(k):
                m[k] = "•" * 8
    return out
