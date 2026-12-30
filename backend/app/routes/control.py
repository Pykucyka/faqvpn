"""Пульт владельца проекта FAQ VPN — отдельный приватный бот и Mini App.

Доступ только у CONTROL_OWNER_ID (6438083786): управление лицензиями, инфраструктурой всех установок
и рассылки владельцам ботов. Работает только на сервере лицензий (LICENSE_SERVER=1).
initData проверяется токеном пульта (CONTROL_BOT_TOKEN), а не основного бота.
"""
import time

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from .. import config, db, license, tg

router = APIRouter(prefix="/api/control")
DAY = 86400
STALE = 2 * DAY   # установка молчит дольше — считаем «не выходит на связь»


def _ctrl_token() -> str:
    return config.CONTROL_BOT_TOKEN or config.BOT_TOKEN


async def owner(x_init_data: str = Header(default="")) -> dict:
    if not license.SERVER:
        raise HTTPException(404)
    # пульт открывается из отдельного бота-пульта или (пока его нет) из основного — но только владельцем
    u = tg.check_init_data(x_init_data, token=config.CONTROL_BOT_TOKEN) if config.CONTROL_BOT_TOKEN else None
    if not u:
        u = tg.check_init_data(x_init_data, token=config.BOT_TOKEN)
    if not u or u["id"] != config.CONTROL_OWNER_ID:
        raise HTTPException(403, "Доступ только у владельца проекта")
    return u


@router.get("/overview")
async def overview(_: dict = Depends(owner)):
    now = db.now()
    revenue = await db.all("SELECT date(paid_at,'unixepoch','localtime') d, SUM(amount) s FROM payments "
                           "WHERE status='paid' AND kind LIKE 'lic_%' AND paid_at>? GROUP BY d", now - 30 * DAY)
    by_day = {r["d"]: r["s"] for r in revenue}
    series = [{"d": time.strftime("%Y-%m-%d", time.localtime(now - (29 - i) * DAY)),
               "v": by_day.get(time.strftime("%Y-%m-%d", time.localtime(now - (29 - i) * DAY)), 0)} for i in range(30)]
    plans = {}
    for r in await db.all("SELECT plan, COUNT(*) c FROM licenses WHERE status='active' GROUP BY plan"):
        plans[r["plan"]] = r["c"]
    return {
        "licenses_active": await db.val("SELECT COUNT(*) FROM licenses WHERE status='active' AND (expires_at=0 OR expires_at>?)", now),
        "licenses_total": await db.val("SELECT COUNT(*) FROM licenses"),
        "lifetime": await db.val("SELECT COUNT(*) FROM licenses WHERE status='active' AND expires_at=0"),
        "revenue_total": await db.val("SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='paid' AND kind LIKE 'lic_%'"),
        "revenue_month": sum(s["v"] for s in series),
        "mrr": (plans.get("month", 0) * license.PLANS["month"]["price"] + plans.get("year", 0) * license.PLANS["year"]["price"] // 12),
        "installs": await db.val("SELECT COUNT(*) FROM licenses WHERE bot_id IS NOT NULL"),
        "online": await db.val("SELECT COUNT(*) FROM licenses WHERE last_check>?", now - STALE),
        "clients": await db.val("SELECT COALESCE(SUM(clients),0) FROM licenses WHERE last_check>?", now - STALE),
        "expiring": await db.val("SELECT COUNT(*) FROM licenses WHERE status='active' AND expires_at BETWEEN ? AND ?", now, now + 7 * DAY),
        "series": series, "plans": plans, "prices": license.public_plans(),
    }


@router.get("/licenses")
async def licenses(q: str = "", filter: str = "all", _: dict = Depends(owner)):  # noqa: A002
    now = db.now()
    where, args = ["1=1"], []
    if q:
        where.append("(key LIKE ? OR bot_username LIKE ? OR domain LIKE ? OR CAST(owner_id AS TEXT)=?)")
        args += [f"%{q.upper()}%", f"%{q.lstrip('@')}%", f"%{q}%", q]
    cond = {"active": "status='active' AND (expires_at=0 OR expires_at>{n})", "expired": "expires_at>0 AND expires_at<{n}",
            "revoked": "status='revoked'", "online": "last_check>{s}", "stale": "bot_id IS NOT NULL AND (last_check IS NULL OR last_check<{s})"}.get(filter)
    if cond:
        where.append(cond.format(n=now, s=now - STALE))
    rows = await db.all(f"SELECT * FROM licenses WHERE {' AND '.join(where)} ORDER BY created_at DESC LIMIT 300", *args)
    return {"items": [{**r, "online": bool(r["last_check"] and r["last_check"] > now - STALE)} for r in rows]}


class IssueIn(BaseModel):
    owner_id: int
    plan: str
    note: str = ""


@router.post("/licenses")
async def issue(body: IssueIn, _: dict = Depends(owner)):
    if body.plan not in license.PLANS:
        raise HTTPException(400, "Неизвестный тариф")
    lic = await license.issue(body.owner_id, body.plan, note=body.note or "выдана из пульта")
    await tg.safe("sendMessage", chat_id=body.owner_id, parse_mode="HTML", text=license.install_text(lic),
                  link_preview_options={"is_disabled": True})
    return lic


class ActionIn(BaseModel):
    action: str
    days: int = 30


@router.post("/licenses/{key}")
async def action(key: str, body: ActionIn, _: dict = Depends(owner)):
    lic = await db.one("SELECT * FROM licenses WHERE key=?", key)
    if not lic:
        raise HTTPException(404, "Ключ не найден")
    if body.action == "revoke":
        await db.run("UPDATE licenses SET status='revoked' WHERE key=?", key)
    elif body.action == "restore":
        await db.run("UPDATE licenses SET status='active' WHERE key=?", key)
    elif body.action == "unbind":
        await db.run("UPDATE licenses SET bot_id=NULL, bot_username=NULL WHERE key=?", key)
    elif body.action == "extend" and lic["expires_at"]:
        await db.run("UPDATE licenses SET expires_at=? WHERE key=?", max(lic["expires_at"], db.now()) + body.days * DAY, key)
    else:
        raise HTTPException(400, "Неизвестное действие")
    await db.log("control", f"{body.action} {key}", lic["owner_id"])
    return await db.one("SELECT * FROM licenses WHERE key=?", key)


class BroadcastIn(BaseModel):
    text: str
    segment: str = "all"   # all | active | expiring | stale


@router.post("/broadcast")
async def broadcast(body: BroadcastIn, _: dict = Depends(owner)):
    if not body.text.strip():
        raise HTTPException(400, "Пустое сообщение")
    now = db.now()
    sql = {"all": "SELECT DISTINCT owner_id FROM licenses",
           "active": "SELECT DISTINCT owner_id FROM licenses WHERE status='active' AND (expires_at=0 OR expires_at>?)",
           "expiring": "SELECT DISTINCT owner_id FROM licenses WHERE status='active' AND expires_at BETWEEN ? AND ?",
           "stale": "SELECT DISTINCT owner_id FROM licenses WHERE bot_id IS NOT NULL AND (last_check IS NULL OR last_check<?)"}
    args = {"all": (), "active": (now,), "expiring": (now, now + 7 * DAY), "stale": (now - STALE,)}[body.segment]
    ids = [r["owner_id"] for r in await db.all(sql[body.segment], *args)]
    sent = 0
    for uid in ids:
        try:
            await tg.call("sendMessage", token=_ctrl_token(), chat_id=uid, text=body.text, parse_mode="HTML",
                          link_preview_options={"is_disabled": True})
            sent += 1
        except tg.TgError:
            pass
        import asyncio
        await asyncio.sleep(0.05)
    await db.log("control", f"рассылка «{body.segment}»: {sent}/{len(ids)}")
    return {"sent": sent, "total": len(ids)}
