"""Вебхуки: Telegram и кассы."""
import hashlib
import json

from fastapi import APIRouter, Header, HTTPException, Request

from .. import bot, config, core, db, payments

router = APIRouter()


def tg_path() -> str:
    return "/tg/" + hashlib.sha256((config.SECRET + config.BOT_TOKEN).encode()).hexdigest()[:24]


def tg_secret() -> str:
    return hashlib.sha256(("s" + config.SECRET + config.BOT_TOKEN).encode()).hexdigest()[:48]


@router.post("/tg/{key}")
async def telegram(key: str, request: Request, x_telegram_bot_api_secret_token: str = Header(default="")):
    if "/tg/" + key != tg_path() or x_telegram_bot_api_secret_token != tg_secret():
        raise HTTPException(404)
    import asyncio
    asyncio.create_task(bot.handle(await request.json()))
    return {"ok": True}


@router.post("/pay/cryptobot")
async def cryptobot(request: Request, crypto_pay_api_signature: str = Header(default="")):
    body = await request.body()
    c = (await payments.conf()).get("cryptobot", {})
    if not c.get("token") or not payments.cryptobot_signature_ok(c["token"], body, crypto_pay_api_signature):
        raise HTTPException(403)
    data = json.loads(body)
    if data.get("update_type") == "invoice_paid":
        inv = data["payload"]
        pay = await db.one("SELECT * FROM payments WHERE id=? AND method='cryptobot'", int(inv.get("payload") or 0))
        if pay and str(inv.get("invoice_id")) == (pay["ext_id"] or ""):
            await core.apply_paid(pay["id"], str(inv["invoice_id"]))
    return {"ok": True}


@router.post("/pay/yookassa")
async def yookassa(request: Request):
    data = await request.json()
    obj = data.get("object") or {}
    pay = await db.one("SELECT * FROM payments WHERE ext_id=? AND method='yookassa'", str(obj.get("id", "")))
    if not pay:
        return {"ok": True}
    real = await payments.yookassa_status(pay["ext_id"])  # не верим телу вебхука — спрашиваем кассу
    if real.get("status") == "succeeded" and real.get("paid"):
        await core.apply_paid(pay["id"], pay["ext_id"])
    elif real.get("status") == "canceled":
        db_ = await db.conn()
        cur = await db_.execute("UPDATE payments SET status='failed' WHERE id=? AND status='pending'", (pay["id"],))
        await db_.commit()
        if cur.rowcount == 1 and pay["promo"]:
            await core.release_promo(pay["promo"], pay["user_id"])
    return {"ok": True}
