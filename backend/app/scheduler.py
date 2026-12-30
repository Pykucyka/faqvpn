"""Фоновые задачи: напоминания об окончании, рассылки, отключение истёкших."""
import asyncio
import json
import logging

from . import config, core, db, render, settings, tg, updates

log = logging.getLogger("scheduler")


def _btn(label: str, open_: str = "plans"):
    if not config.PUBLIC_URL:
        return None
    return {"inline_keyboard": [[{"text": label, "style": "primary",
                                  "web_app": {"url": f"{config.PUBLIC_URL}/?open={open_}"}}]]}


async def _send(uid: int, text: str, markup=None) -> bool:
    try:
        await tg.call("sendMessage", chat_id=uid, text=text, parse_mode="HTML", reply_markup=markup,
                      link_preview_options={"is_disabled": True})
        return True
    except tg.TgError as e:
        if e.code == 403:
            await db.run("UPDATE users SET blocked_bot=1 WHERE id=?", uid)
        elif e.retry_after:
            await asyncio.sleep(e.retry_after)
        return False


async def reminders() -> None:
    """Напоминания ДО конца подписки за N часов (24/12/3) и запуск воронки возврата после."""
    s, tx = await settings.get(), await settings.texts()
    t = db.now()
    hours = sorted(s.get("remind_hours") or [24, 12, 3], reverse=True)
    horizon = (max(hours) + 1) * 3600 if hours else 3600
    rows = await db.all("SELECT s.*, u.banned, u.blocked_bot FROM subs s JOIN users u ON u.id=s.user_id WHERE s.id IN "
                        "(SELECT MAX(id) FROM subs GROUP BY user_id) AND s.expire_at > ? AND s.expire_at < ?",
                        t - 1, t + horizon)
    for sub in rows:
        if sub["banned"] or sub["blocked_bot"]:
            continue
        left_h = (sub["expire_at"] - t) / 3600
        mark = next((h for h in hours if left_h <= h), None)
        if mark is None:
            continue
        key = f"h{mark}"
        done = set(filter(None, sub["notified"].split(",")))
        if key in done:
            continue
        text = tx["expire_hours"].format(hours_left=mark, expire_date=core.fdate(sub["expire_at"]))
        if await _send(sub["user_id"], text, _btn("Продлить за минуту")):
            done.add(key)
            await db.run("UPDATE subs SET notified=? WHERE id=?", ",".join(sorted(done)), sub["id"])
            await asyncio.sleep(0.05)


async def winback() -> None:
    """Воронка возврата: шаги после окончания подписки с растущей скидкой. Один шаг — одно сообщение."""
    s = await settings.get()
    wb = s.get("winback") or {}
    if not wb.get("enabled") or not wb.get("steps"):
        return
    t, cur = db.now(), s["currency"]
    maxh = max(st["after_h"] for st in wb["steps"])
    # последняя подписка клиента истекла и с тех пор прошло не больше (макс. шаг + 1 день)
    rows = await db.all("SELECT s.*, u.banned, u.blocked_bot FROM subs s JOIN users u ON u.id=s.user_id WHERE s.id IN "
                        "(SELECT MAX(id) FROM subs GROUP BY user_id) AND s.expire_at < ? AND s.expire_at > ?",
                        t, t - (maxh + 24) * 3600)
    for sub in rows:
        if sub["banned"] or sub["blocked_bot"]:
            continue
        gone_h = (t - sub["expire_at"]) / 3600
        done = set(filter(None, sub["notified"].split(",")))
        for i, st in enumerate(wb["steps"]):
            key = f"wb{i}"
            if key in done or gone_h < st["after_h"]:
                continue
            percent = st.get("percent", 0)
            markup = _btn("Вернуться со скидкой" if percent else "Продлить подписку")
            if percent:
                ttl = st.get("ttl_h", 48)
                # перевыпускаем личный купон на этот шаг
                await db.run("DELETE FROM offers WHERE user_id=? AND source=? AND used=0", sub["user_id"], key)
                await db.run("INSERT INTO offers(user_id,percent,source,created_at,expires_at) VALUES(?,?,?,?,?)",
                             sub["user_id"], percent, key, t, t + ttl * 3600)
                text = st["text"].format(percent=percent, ttl_h=st.get("ttl_h", 48), currency=cur)
                text += f"\n\nСкидка уже закреплена за тобой и действует {st.get('ttl_h', 48)} ч."
            else:
                text = st["text"].format(percent=0, ttl_h=0, currency=cur)
            if await _send(sub["user_id"], text, markup):
                done.add(key)
                await db.run("UPDATE subs SET notified=? WHERE id=?", ",".join(sorted(done)), sub["id"])
                await db.log("winback", f"шаг {i} (−{percent}%)", sub["user_id"])
                await asyncio.sleep(0.05)
            break   # не больше одного шага воронки за проход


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
            if tick % 6 == 0:   # раз в 3 минуты
                await reminders()
                await winback()
            if tick % 20 == 0:
                await expire_payments()
        except Exception:
            log.exception("scheduler")
        tick += 1
        await asyncio.sleep(30)
