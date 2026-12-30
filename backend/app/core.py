"""Бизнес-логика: клиенты, подписки, пробник, оплаты, промокоды, рефералы."""
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from . import config, db, panels, settings, tg

log = logging.getLogger("core")
DAY = 86400
TZ = ZoneInfo(config.TZ)


# ---------- формат ----------
def fdate(ts: int) -> str:
    return datetime.fromtimestamp(ts, TZ).strftime("%d.%m.%Y") if ts else "—"


def fbytes(n: int) -> str:
    gb = n / 1024 ** 3
    return f"{gb:.1f} ГБ" if gb < 100 else f"{gb:.0f} ГБ"


def bar(used: int, limit: int, width: int = 10) -> str:
    if not limit:
        return "▰" * width
    filled = min(width, round(used / limit * width))
    return "▰" * filled + "▱" * (width - filled)


def is_admin(uid: int) -> bool:
    return uid in config.ADMIN_IDS


# ---------- клиенты ----------
async def fire(event: str, data: dict) -> None:
    """Исходящий вебхук для интеграций владельца (CRM, Google Sheets, n8n, Make). Не роняет основной поток."""
    import asyncio
    url = (await settings.get()).get("webhook_url")
    if not url:
        return
    async def _send():
        import httpx
        try:
            async with httpx.AsyncClient(timeout=10) as c:
                await c.post(url, json={"event": event, "at": db.now(), **data})
        except httpx.HTTPError:
            pass
    asyncio.create_task(_send())


async def upsert_user(u: dict, start: str = "") -> tuple[dict, bool]:
    row = await db.one("SELECT * FROM users WHERE id=?", u["id"])
    t = db.now()
    if row:
        await db.run("UPDATE users SET username=?, first_name=?, last_seen=?, blocked_bot=0 WHERE id=?",
                     u.get("username"), u.get("first_name"), t, u["id"])
        return {**row, "username": u.get("username"), "first_name": u.get("first_name")}, False
    ref_by, source = None, None
    if start.startswith("ref_") and start[4:].isdigit() and int(start[4:]) != u["id"]:
        if await db.one("SELECT 1 FROM users WHERE id=?", int(start[4:])):
            ref_by = int(start[4:])
    elif start.startswith("c_"):
        camp = await db.one("SELECT * FROM campaigns WHERE code=?", start[2:40])
        if camp:
            source = camp["source"] or camp["code"]
            await db.run("UPDATE campaigns SET clicks=clicks+1 WHERE code=?", camp["code"])
    elif start.startswith(("src_", "utm_")):
        source = start[4:40]
    await db.run("INSERT INTO users(id,username,first_name,lang,ref_by,source,created_at,last_seen) "
                 "VALUES(?,?,?,?,?,?,?,?)", u["id"], u.get("username"), u.get("first_name"),
                 u.get("language_code"), ref_by, source, t, t)
    await db.log("join", f"новый клиент{' по рефке ' + str(ref_by) if ref_by else ''}", u["id"])
    await fire("user_joined", {"user_id": u["id"], "username": u.get("username"), "source": source, "ref_by": ref_by})
    if ref_by:
        s, tx = await settings.get(), await settings.texts()
        if s["ref_enabled"]:
            await tg.safe("sendMessage", chat_id=ref_by, parse_mode="HTML",
                          text=tx["ref_joined"].format(percent=s["ref_percent"]))
    return await db.one("SELECT * FROM users WHERE id=?", u["id"]), True


async def last_sub(user_id: int) -> dict | None:
    return await db.one("SELECT * FROM subs WHERE user_id=? ORDER BY id DESC LIMIT 1", user_id)


async def sub_state(user_id: int, live: bool = True) -> dict:
    """Всё, что нужно показать клиенту о подписке. Живые цифры трафика — из панели."""
    sub = await last_sub(user_id)
    if not sub:
        return {"status": "none"}
    st = {"status": "active" if sub["expire_at"] > db.now() else "expired", "expire_at": sub["expire_at"],
          "expire_date": fdate(sub["expire_at"]), "days_left": max(0, -(-(sub["expire_at"] - db.now()) // DAY)),
          "devices": sub["devices"], "traffic_gb": sub["traffic_gb"], "used": 0,
          "limit": sub["traffic_gb"] * 1024 ** 3, "sub_url": sub["sub_url"], "is_trial": bool(sub["is_trial"]),
          "plan": "", "panel_id": sub["panel_id"], "online_at": 0}
    if sub["plan_id"]:
        st["plan"] = await db.val("SELECT name FROM plans WHERE id=?", sub["plan_id"]) or ""
    elif sub["is_trial"]:
        st["plan"] = "Пробный период"
    if live and sub["panel_uid"]:
        try:
            p = await panels.get(sub["panel_id"])
            pu = await p.get(sub["panel_uid"])
            st.update(used=pu.used_bytes, limit=pu.limit_bytes, online_at=pu.online_at,
                      sub_url=pu.sub_url or sub["sub_url"])
            st["features"] = sorted(p.FEATURES)
        except Exception as e:  # noqa: BLE001 — панель лежит: показываем то, что знаем
            log.warning("panel get %s: %s", user_id, e)
    return st


async def grant(user_id: int, days: int, *, plan: dict | None = None, traffic_gb: int | None = None,
                devices: int | None = None, is_trial: bool = False) -> dict:
    """Продлить (или выдать) подписку на days дней. Продление считается от даты окончания, если она в будущем."""
    sub = await last_sub(user_id)
    t = db.now()
    tgb = traffic_gb if traffic_gb is not None else (plan["traffic_gb"] if plan else (sub or {}).get("traffic_gb", 0))
    dev = devices if devices is not None else (plan["devices"] if plan else (sub or {}).get("devices", 3))
    user = await db.one("SELECT username FROM users WHERE id=?", user_id) or {}
    if days < 0 and not (sub and sub["panel_uid"]):
        raise panels.PanelError("нечего сокращать: подписки нет")
    if sub and sub["panel_uid"]:
        # продление — от даты окончания или от «сейчас», если уже истекла; сокращение — от даты окончания
        expire = (max(sub["expire_at"], t) if days > 0 else sub["expire_at"]) + days * DAY
        p = await panels.get(sub["panel_id"])
        await p.update(sub["panel_uid"], expire_at=expire, traffic_gb=tgb, devices=dev, enabled=True)
        await db.run("UPDATE subs SET expire_at=?, traffic_gb=?, devices=?, plan_id=COALESCE(?,plan_id), "
                     "is_trial=?, notified='' WHERE id=?", expire, tgb, dev, plan["id"] if plan else None,
                     int(is_trial and sub["is_trial"]), sub["id"])
    else:
        expire = t + days * DAY
        p = await panels.default()
        pu = await p.create(user_id, user.get("username") or "", expire, tgb, dev)
        await db.run("INSERT INTO subs(user_id,plan_id,panel_id,panel_uid,sub_url,expire_at,traffic_gb,devices,"
                     "is_trial,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)", user_id, plan["id"] if plan else None,
                     p.id, pu.uid, pu.sub_url, expire, tgb, dev, int(is_trial), t)
    await db.log("grant", f"+{days} дн.{' (пробник)' if is_trial else ''}", user_id)
    return await last_sub(user_id)


LIMIT_TEXT = "Сейчас мы не принимаем новых клиентов. Загляни чуть позже или напиши в поддержку."


async def notify_limit() -> None:
    """Раз в сутки — админам: бесплатный лимит клиентов исчерпан."""
    from . import license
    day = db.now() // 86400
    if await db.kv_get("limit_notified") == day:
        return
    await db.kv_set("limit_notified", day)
    for a in config.ADMIN_IDS:
        await tg.safe("sendMessage", chat_id=a, parse_mode="HTML",
                      text=f"⚠️ <b>Достигнут лимит бесплатного тарифа — {license.FREE_LIMIT} активных клиентов.</b>\n"
                           "Новые клиенты сейчас не могут подключиться (старые продлеваются как обычно).\n\n"
                           "Лицензия Pro снимает лимит: https://t.me/FAQvpnbot?start=license")


async def trial_available(user: dict) -> bool:
    s = await settings.get()
    return bool(s["trial_enabled"]) and not user.get("trial_used") and not await last_sub(user["id"])


async def activate_trial(user: dict) -> tuple[bool, str]:
    s, tx = await settings.get(), await settings.texts()
    if not s["trial_enabled"]:
        return False, tx["trial_off"]
    if not await trial_available(user):
        price = await db.val("SELECT MIN(price) FROM plans WHERE active=1") or 0
        return False, tx["trial_used"].format(min_price=price, currency=s["currency"])
    from . import license
    if not await license.can_accept_new_client():
        await notify_limit()
        return False, LIMIT_TEXT
    days = s["trial_days"] + (s["ref_welcome_days"] if user.get("ref_by") and s["ref_enabled"] else 0)
    db_ = await db.conn()
    cur = await db_.execute("UPDATE users SET trial_used=1 WHERE id=? AND trial_used=0", (user["id"],))
    await db_.commit()
    if cur.rowcount != 1:  # параллельный второй запрос
        return False, "Пробный период уже активирован."
    try:
        await grant(user["id"], days, traffic_gb=s["trial_traffic_gb"], devices=s["trial_devices"], is_trial=True)
    except Exception:
        await db.run("UPDATE users SET trial_used=0 WHERE id=?", user["id"])
        log.exception("trial")
        return False, tx["panel_error"]
    return True, tx["trial_ok"].format(days=days)


# ---------- цены и промокоды ----------
async def promo_check(code: str, user_id: int) -> dict | None:
    p = await db.one("SELECT * FROM promos WHERE code=? COLLATE NOCASE", code.strip())
    if not p or p["uses_left"] <= 0 or (p["expires_at"] and p["expires_at"] < db.now()):
        return None
    if await db.one("SELECT 1 FROM promo_uses WHERE code=? AND user_id=?", p["code"], user_id):
        return None
    return p


async def active_offer(user_id: int) -> dict | None:
    """Личная скидка из воронки возврата — применяется автоматически, лучшая из действующих."""
    return await db.one("SELECT * FROM offers WHERE user_id=? AND used=0 AND expires_at>? ORDER BY percent DESC LIMIT 1",
                        user_id, db.now())


async def price_for(plan: dict, user_id: int, code: str = "") -> tuple[int, dict | None]:
    promo = await promo_check(code, user_id) if code else None
    if promo and promo["kind"] == "percent":
        return max(1, round(plan["price"] * (100 - promo["value"]) / 100)), promo
    offer = await active_offer(user_id)   # купон из воронки, если промокод не введён
    if offer:
        return max(1, round(plan["price"] * (100 - offer["percent"]) / 100)), {"code": f"offer:{offer['id']}", "kind": "percent", "value": offer["percent"]}
    return plan["price"], None


async def use_promo(code: str, user_id: int) -> bool:
    """Атомарно занять активацию: один раз на клиента и не больше лимита. False — уже не досталось."""
    db_ = await db.conn()
    if code.startswith("offer:"):   # личный купон воронки — занимаем, если ещё действует
        cur = await db_.execute("UPDATE offers SET used=1 WHERE id=? AND user_id=? AND used=0 AND expires_at>?",
                                (int(code.split(":")[1]), user_id, db.now()))
        await db_.commit()
        return cur.rowcount == 1
    cur = await db_.execute("INSERT OR IGNORE INTO promo_uses(code,user_id,at) VALUES(?,?,?)", (code, user_id, db.now()))
    if cur.rowcount != 1:
        await db_.commit()
        return False
    cur = await db_.execute("UPDATE promos SET uses_left=uses_left-1, used=used+1 WHERE code=? AND uses_left>0", (code,))
    if cur.rowcount != 1:
        await db_.execute("DELETE FROM promo_uses WHERE code=? AND user_id=?", (code, user_id))
    await db_.commit()
    return cur.rowcount == 1


async def release_promo(code: str, user_id: int) -> None:
    """Вернуть активацию, если оплата со скидкой не состоялась."""
    db_ = await db.conn()
    if code.startswith("offer:"):
        await db_.execute("UPDATE offers SET used=0 WHERE id=? AND user_id=?", (int(code.split(":")[1]), user_id))
        await db_.commit()
        return
    cur = await db_.execute("DELETE FROM promo_uses WHERE code=? AND user_id=?", (code, user_id))
    if cur.rowcount == 1:
        await db_.execute("UPDATE promos SET uses_left=uses_left+1, used=used-1 WHERE code=?", (code,))
    await db_.commit()


async def redeem_promo(code: str, user_id: int) -> tuple[bool, str]:
    """Промокоды на дни и на баланс применяются сразу; на скидку — при оплате тарифа."""
    p = await promo_check(code, user_id)
    s = await settings.get()
    if not p:
        return False, "Такого промокода нет, он закончился или уже использован."
    if p["kind"] == "percent":
        return True, f"Скидка {p['value']}% применится при оплате тарифа."
    if not await use_promo(p["code"], user_id):
        return False, "Такого промокода нет, он закончился или уже использован."
    if p["kind"] == "days":
        await grant(user_id, p["value"])
        return True, f"+{p['value']} дн. к подписке."
    await db.run("UPDATE users SET balance=balance+? WHERE id=?", p["value"], user_id)
    return True, f"+{p['value']}{s['currency']} на баланс."


# ---------- оплаты ----------
async def create_payment(user_id: int, amount: int, method: str, kind: str, plan_id: int | None = None,
                         promo: str | None = None) -> int:
    return await db.run("INSERT INTO payments(user_id,amount,method,kind,plan_id,promo,created_at) "
                        "VALUES(?,?,?,?,?,?,?)", user_id, amount, method, kind, plan_id, promo, db.now())


async def apply_paid(payment_id: int, ext_id: str = "") -> bool:
    """Зачислить оплату. Идемпотентно: повторный вебхук ничего не сделает."""
    db_ = await db.conn()
    cur = await db_.execute("UPDATE payments SET status='paid', paid_at=?, ext_id=COALESCE(NULLIF(?,''),ext_id) "
                            "WHERE id=? AND status IN ('pending','expired')", (db.now(), ext_id, payment_id))
    await db_.commit()
    if cur.rowcount != 1:
        return False
    pay = await db.one("SELECT * FROM payments WHERE id=?", payment_id)
    if pay["promo"] and pay["promo"].startswith("offer:"):
        await db.run("UPDATE offers SET used=1 WHERE id=?", int(pay["promo"].split(":")[1]))
    elif pay["promo"] and not await db.one("SELECT 1 FROM promo_uses WHERE code=? AND user_id=?", pay["promo"], pay["user_id"]):
        await use_promo(pay["promo"], pay["user_id"])  # счёт истекал и промокод вернули — занимаем снова
    s, tx = await settings.get(), await settings.texts()
    uid = pay["user_id"]
    if pay["kind"].startswith("lic_"):
        from . import license
        plan = pay["kind"][4:]
        # защита в глубину: лицензия — только на сервере лицензий, известный тариф, Stars (или тест админа), полная сумма
        if (not license.SERVER or plan not in license.PLANS or pay["amount"] < min(license.PLANS[plan]["price"], license.plan_price(plan))
                or not (pay["method"] == "stars" or (pay["method"] == "demo" and is_admin(uid)))):
            await db.run("UPDATE payments SET status='error' WHERE id=?", payment_id)
            await db.log("error", f"подозрительная оплата лицензии #{payment_id}", uid)
            return False
        lic = await license.issue(uid, plan, payment_id)
        await tg.safe("sendMessage", chat_id=uid, parse_mode="HTML", text=license.install_text(lic),
                      link_preview_options={"is_disabled": True})
        await db.log("pay", f"{pay['amount']}{s['currency']} {pay['method']} лицензия {pay['kind'][4:]}", uid)
        for a in config.ADMIN_IDS:
            await tg.safe("sendMessage", chat_id=a, text=f"💰 Продана лицензия {pay['kind'][4:]} за {pay['amount']}₽ "
                          f"({pay['method']}) — клиент {uid}")
        return True
    if pay["kind"] == "plan":
        plan = await db.one("SELECT * FROM plans WHERE id=?", pay["plan_id"])  # промокод занят ещё при создании счёта
        try:
            sub = await grant(uid, plan["days"], plan=plan)
        except Exception as e:
            # деньги получены, а панель не ответила: помечаем и зовём админов, чтобы выдали руками
            await db.run("UPDATE payments SET status='error' WHERE id=?", payment_id)
            await db.log("error", f"оплата #{payment_id} получена, но подписка не выдана: {e}", uid)
            for a in config.ADMIN_IDS:
                await tg.safe("sendMessage", chat_id=a, text=f"⚠️ Оплата #{payment_id} от {uid} получена, "
                              f"но панель не выдала подписку: {e}\nВыдай вручную: /give {uid} {plan['days']}")
            raise
        await tg.safe("sendMessage", chat_id=uid, parse_mode="HTML",
                      text=tx["paid_ok"].format(expire_date=fdate(sub["expire_at"])))
    else:
        await db.run("UPDATE users SET balance=balance+? WHERE id=?", pay["amount"], uid)
        await tg.safe("sendMessage", chat_id=uid, parse_mode="HTML",
                      text=tx["topup_ok"].format(amount=pay["amount"], currency=s["currency"]))
    await db.log("pay", f"{pay['amount']}{s['currency']} {pay['method']} {pay['kind']}", uid)
    await fire("payment", {"user_id": uid, "amount": pay["amount"], "method": pay["method"], "kind": pay["kind"]})
    await referral_reward(uid, pay["amount"], pay["method"])
    return True


async def referral_reward(user_id: int, amount: int, method: str) -> None:
    s, tx = await settings.get(), await settings.texts()
    if not s["ref_enabled"] or method == "balance":
        return
    ref = await db.val("SELECT ref_by FROM users WHERE id=?", user_id)
    bonus = amount * s["ref_percent"] // 100
    if ref and bonus > 0:
        await db.run("UPDATE users SET balance=balance+? WHERE id=?", bonus, ref)
        await tg.safe("sendMessage", chat_id=ref, parse_mode="HTML",
                      text=tx["ref_reward"].format(amount=bonus, currency=s["currency"]))


async def buy_with_balance(user_id: int, plan_id: int, code: str = "") -> tuple[bool, str]:
    plan = await db.one("SELECT * FROM plans WHERE id=? AND active=1", plan_id)
    if not plan:
        return False, "Тариф не найден"
    price, promo = await price_for(plan, user_id, code)
    if promo and not await use_promo(promo["code"], user_id):
        return False, "Промокод уже использован"
    db_ = await db.conn()
    cur = await db_.execute("UPDATE users SET balance=balance-? WHERE id=? AND balance>=?", (price, user_id, price))
    await db_.commit()
    if cur.rowcount != 1:
        if promo:
            await release_promo(promo["code"], user_id)
        return False, "Не хватает денег на балансе"
    pid = await create_payment(user_id, price, "balance", "plan", plan_id, promo["code"] if promo else None)
    try:
        await apply_paid(pid)
    except Exception:
        # сюда попадаем только если панель не выдала подписку (уведомления не бросают исключений)
        log.exception("balance buy")
        await db.run("UPDATE users SET balance=balance+? WHERE id=?", price, user_id)
        await db.run("UPDATE payments SET status='failed' WHERE id=?", pid)
        if promo:
            await release_promo(promo["code"], user_id)
        return False, (await settings.texts())["panel_error"]
    return True, "Готово"
