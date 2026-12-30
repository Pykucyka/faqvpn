"""Фоновые задачи: напоминания об окончании, рассылки, отключение истёкших."""
import asyncio
import json
import logging

from . import config, core, db, render, settings, tg, updates

log = logging.getLogger("scheduler")


async def reminders() -> None:
    s, tx = await settings.get(), await settings.texts()
    t = db.now()
    rows = await db.all("SELECT s.*, u.banned, u.blocked_bot FROM subs s JOIN users u ON u.id=s.user_id WHERE s.id IN "
                        "(SELECT MAX(id) FROM subs GROUP BY user_id) AND s.expire_at > ? AND s.expire_at < ?",
                        t - 86400, t + (max(s["remind_days"] or [0]) + 1) * 86400)
    for sub in rows:
        if sub["banned"] or sub["blocked_bot"]:
            continue
        left = sub["expire_at"] - t
        days = left // 86400 if left > 0 else -1
        mark = f"d{days}" if left > 0 else "exp"
        done = set(filter(None, sub["notified"].split(",")))
        if mark in done or (left > 0 and days not in s["remind_days"]):
            continue
        if left <= 0:
            text = tx["expired"]
        elif days == 0:
            text = tx["expire_today"]
        else:
            text = tx["expire_soon"].format(days_left=days, expire_date=core.fdate(sub["expire_at"]))
        markup = None
        if config.PUBLIC_URL:
            markup = {"inline_keyboard": [[{"text": "Продлить", "style": "primary",
                                            "web_app": {"url": config.PUBLIC_URL + "/?open=plans"}}]]}
        try:
            await tg.call("sendMessage", chat_id=sub["user_id"], text=text, parse_mode="HTML", reply_markup=markup)
        except tg.TgError as e:
            if e.code == 403:
                await db.run("UPDATE users SET blocked_bot=1 WHERE id=?", sub["user_id"])
            elif e.retry_after:
                await asyncio.sleep(e.retry_after)
                continue
        done.add(mark)
        await db.run("UPDATE subs SET notified=? WHERE id=?", ",".join(sorted(done)), sub["id"])
        await asyncio.sleep(0.05)


SEGMENT_SQL = {
    "all": "SELECT id FROM users WHERE banned=0 AND blocked_bot=0",
    "active": "SELECT DISTINCT u.id FROM users u JOIN subs s ON s.user_id=u.id WHERE s.expire_at>{t} "
              "AND u.banned=0 AND u.blocked_bot=0",
    "expired": "SELECT u.id FROM users u WHERE u.banned=0 AND u.blocked_bot=0 AND EXISTS(SELECT 1 FROM subs s "
               "WHERE s.user_id=u.id) AND NOT EXISTS(SELECT 1 FROM subs s WHERE s.user_id=u.id AND s.expire_at>{t})",
    "trial": "SELECT DISTINCT u.id FROM users u JOIN subs s ON s.user_id=u.id WHERE s.is_trial=1 AND "
             "s.expire_at>{t} AND u.banned=0 AND u.blocked_bot=0",
    "never_paid": "SELECT id FROM users u WHERE banned=0 AND blocked_bot=0 AND NOT EXISTS(SELECT 1 FROM payments p "
                  "WHERE p.user_id=u.id AND p.status='paid')",
    "no_sub": "SELECT id FROM users u WHERE banned=0 AND blocked_bot=0 AND NOT EXISTS(SELECT 1 FROM subs s "
              "WHERE s.user_id=u.id)",
}


def _bc_markup(button: str) -> dict | None:
    if "|" not in button:
        return None
    text, target = (x.strip() for x in button.split("|", 1))
    if target.startswith("webapp:") and config.PUBLIC_URL:
        return {"inline_keyboard": [[{"text": text, "web_app": {"url": f"{config.PUBLIC_URL}/?open={target[7:]}"}}]]}
    if target.startswith("https://"):
        return {"inline_keyboard": [[{"text": text, "url": target}]]}
    return None


async def broadcasts() -> None:
    bc = await db.one("SELECT * FROM broadcasts WHERE status IN ('queued','running') ORDER BY id LIMIT 1")
    if not bc:
        return
    ids = [r["id"] for r in await db.all(SEGMENT_SQL[bc["segment"]].format(t=db.now()))]
    await db.run("UPDATE broadcasts SET status='running', total=? WHERE id=?", len(ids), bc["id"])
    markup = _bc_markup(bc["button"])
    done = bc["sent"] + bc["failed"]
    for i, uid in enumerate(ids[done:], start=done):
        if i % 25 == 0:
            st = await db.val("SELECT status FROM broadcasts WHERE id=?", bc["id"])
            if st == "cancelled":
                return
        try:
            await tg.call("sendMessage", chat_id=uid, text=bc["text"], parse_mode="HTML", reply_markup=markup)
            await db.run("UPDATE broadcasts SET sent=sent+1 WHERE id=?", bc["id"])
        except tg.TgError as e:
            if e.retry_after:
                await asyncio.sleep(e.retry_after + 1)
            if e.code == 403:
                await db.run("UPDATE users SET blocked_bot=1 WHERE id=?", uid)
            await db.run("UPDATE broadcasts SET failed=failed+1 WHERE id=?", bc["id"])
        await asyncio.sleep(0.04)  # ~25 сообщений в секунду
    await db.run("UPDATE broadcasts SET status='done' WHERE id=?", bc["id"])


async def expire_payments() -> None:
    """Счета, не оплаченные за сутки, закрываем и возвращаем занятые ими промокоды."""
    rows = await db.all("SELECT id, user_id, promo FROM payments WHERE status='pending' AND created_at<?", db.now() - 86400)
    for p in rows:
        db_ = await db.conn()
        # 'expired', а не 'failed': если касса всё же подтвердит оплату позже, apply_paid её зачислит
        cur = await db_.execute("UPDATE payments SET status='expired' WHERE id=? AND status='pending'", (p["id"],))
        await db_.commit()
        if cur.rowcount == 1 and p["promo"]:
            await core.release_promo(p["promo"], p["user_id"])


async def loop() -> None:
    tick = 0
    while True:
        try:
            await broadcasts()
            if tick % 2880 == 20:  # раз в сутки (тик — 30 с), первый раз через 10 минут после старта
                await updates.notify_new_version()
            if tick % 10 == 0:
                await reminders()
                await expire_payments()
        except Exception:
            log.exception("scheduler")
        tick += 1
        await asyncio.sleep(30)
