"""Обработка апдейтов бота: меню из конструктора, пробник, оплата Stars, быстрые команды админа."""
import html
import logging
import re

from . import __version__, cache, community, config, core, db, render, settings, tg, updates

log = logging.getLogger("bot")

COMMANDS = [{"command": "start", "description": "Открыть VPN"}]
ADMIN_HELP = (
    "<b>Быстрые команды</b>\n"
    "/admin — открыть админку\n"
    "/stats — цифры за сегодня\n"
    "/user 12345 — карточка клиента (или @username)\n"
    "/give 12345 30 — добавить дней\n"
    "/balance 12345 500 — пополнить баланс (минус — списать)\n"
    "/ban 12345 · /unban 12345\n"
    "/emoji — ответь на сообщение с премиум-эмодзи, пришлю их ID для конструктора\n"
    "/update — проверить и установить обновление\n"
    "/community — топики и правила в чате сообщества\n"
    "/news текст — опубликовать новость в сообществе"
)


async def setup() -> None:
    me = await tg.call("getMe")
    await db.kv_set("bot_me", {"id": me["id"], "username": me["username"], "name": me["first_name"]})
    await tg.safe("setMyCommands", commands=COMMANDS)
    if config.PUBLIC_URL:
        await tg.safe("setChatMenuButton", menu_button={"type": "web_app", "text": "Кабинет",
                                                        "web_app": {"url": config.PUBLIC_URL + "/?open=home"}})


def _uid(update: dict) -> int:
    for k in ("message", "callback_query", "pre_checkout_query"):
        if k in update:
            return (update[k].get("from") or {}).get("id", 0)
    return 0


async def handle(update: dict) -> None:
    # Защита от флуда: не больше 25 действий за 10 секунд на пользователя.
    # Платёжные апдейты не ограничиваем — иначе можно потерять подтверждение оплаты.
    uid = _uid(update)
    is_pay = "pre_checkout_query" in update or "successful_payment" in update.get("message", {})
    if uid and not is_pay and await cache.hit(f"flood:{uid}", 10, 25):
        if "callback_query" in update:
            await tg.safe("answerCallbackQuery", callback_query_id=update["callback_query"]["id"],
                          text="Слишком часто, подожди секунду", show_alert=False)
        return
    try:
        if "message" in update:
            await on_message(update["message"])
        elif "callback_query" in update:
            await on_callback(update["callback_query"])
        elif "pre_checkout_query" in update:
            await on_pre_checkout(update["pre_checkout_query"])
        elif "my_chat_member" in update:
            from . import license
            if license.SERVER:
                await community.on_member(update["my_chat_member"])
    except Exception:
        log.exception("update %s", update.get("update_id"))


async def on_message(m: dict) -> None:
    chat = m["chat"]
    if chat["type"] != "private":
        return
    u = m["from"]
    if "successful_payment" in m:
        payload = m["successful_payment"]["invoice_payload"]
        if payload.startswith("pay:"):
            await core.apply_paid(int(payload[4:]), m["successful_payment"]["telegram_payment_charge_id"])
        return
    text = m.get("text") or ""
    cmd, _, arg = text.partition(" ")
    cmd = cmd.split("@")[0].lower()
    user, _ = await core.upsert_user(u, arg if cmd == "/start" else "")
    if user["banned"]:
        await tg.safe("sendMessage", chat_id=u["id"], text=(await settings.texts())["banned"])
        return
    if cmd == "/start":
        if arg == "license" and config.PUBLIC_URL:
            from . import license
            if license.SERVER:
                lic = await license.issue_free(u["id"])
                await tg.safe("sendMessage", chat_id=u["id"], parse_mode="HTML",
                              text="<b>FAQ VPN — свой VPN-сервис за минуту</b>\nБесплатно до 50 клиентов. Вот твой ключ для установки:\n\n"
                                   f"<code>{lic['key']}</code>\n\nУстановка на сервер Ubuntu:\n"
                                   "<code>curl -fsSL https://raw.githubusercontent.com/Pykucyka/faqvpn/main/install.sh | sudo bash</code>\n"
                                   "Мастер спросит этот ключ. Нужно больше 50 клиентов — тариф Pro в кнопке ниже.",
                              reply_markup={"inline_keyboard": [[{"text": "Тарифы Pro", "style": "primary",
                                                                  "web_app": {"url": config.PUBLIC_URL + "/?open=license"}}]]})
                return
        if arg.startswith("promo_"):
            ok, msg = await core.redeem_promo(arg[6:], u["id"])
            await tg.safe("sendMessage", chat_id=u["id"], text=("🎟 " if ok else "") + msg)
        await render.show(u["id"], "main", user)
    elif cmd == "/help":
        await render.show(u["id"], "help", user)
    elif core.is_admin(u["id"]) or (config.DEMO_MODE and cmd == "/admin"):
        await admin_command(u, cmd, arg.strip(), m)
    else:
        await render.show(u["id"], "main", user)


async def on_callback(q: dict) -> None:
    u, data, msg = q["from"], q.get("data", ""), q.get("message")
    user, _ = await core.upsert_user(u)
    if user["banned"]:
        await tg.safe("answerCallbackQuery", callback_query_id=q["id"], text="Доступ ограничен", show_alert=True)
        return
    if data.startswith("s:"):
        await tg.safe("answerCallbackQuery", callback_query_id=q["id"])
        await render.show(u["id"], data[2:], user, edit_msg=msg)
    elif data == "upd:go":
        if not core.is_admin(u["id"]):
            await tg.safe("answerCallbackQuery", callback_query_id=q["id"])
            return
        res = updates.request(u["id"])
        await tg.safe("answerCallbackQuery", callback_query_id=q["id"], text="Обновляю…" if res == "ok" else res[:190],
                      show_alert=res != "ok")
        if res == "ok" and msg:
            await tg.safe("editMessageReplyMarkup", chat_id=u["id"], message_id=msg["message_id"],
                          reply_markup={"inline_keyboard": []})
            await tg.safe("sendMessage", chat_id=u["id"], text="⏳ Обновление запущено. Бот перезапустится и напишет, "
                          "когда всё будет готово (обычно 1–3 минуты).")
    elif data == "trial":
        ok, text = await core.activate_trial(user)
        await tg.safe("answerCallbackQuery", callback_query_id=q["id"], text=re.sub(r"<[^>]+>", "", text)[:190],
                      show_alert=not ok)
        if ok:
            user = await db.one("SELECT * FROM users WHERE id=?", u["id"])
            await render.show(u["id"], "main", user, edit_msg=msg)
    else:
        await tg.safe("answerCallbackQuery", callback_query_id=q["id"])


async def on_pre_checkout(q: dict) -> None:
    payload = q.get("invoice_payload", "")
    pay = await db.one("SELECT status FROM payments WHERE id=?", int(payload[4:])) if payload.startswith("pay:") \
        and payload[4:].isdigit() else None
    if pay and pay["status"] == "pending":
        await tg.safe("answerPreCheckoutQuery", pre_checkout_query_id=q["id"], ok=True)
    else:
        await tg.safe("answerPreCheckoutQuery", pre_checkout_query_id=q["id"], ok=False,
                      error_message="Счёт устарел, создай новый в кабинете.")


async def find_user(arg: str) -> dict | None:
    arg = arg.strip().lstrip("@")
    if arg.isdigit():
        return await db.one("SELECT * FROM users WHERE id=?", int(arg))
    return await db.one("SELECT * FROM users WHERE username=? COLLATE NOCASE", arg) if arg else None


async def user_card(user: dict) -> str:
    st = await core.sub_state(user["id"])
    s = await settings.get()
    paid = await db.val("SELECT COALESCE(SUM(amount),0) FROM payments WHERE user_id=? AND status='paid' "
                        "AND method!='balance'", user["id"])
    sub = "нет подписки" if st["status"] == "none" else (
        f"{st['plan'] or 'подписка'} до {st['expire_date']} ({'активна' if st['status'] == 'active' else 'истекла'})")
    return (f"<b>{html.escape(user['first_name'] or '')}</b> {('@' + user['username']) if user['username'] else ''}\n"
            f"ID <code>{user['id']}</code>\n{sub}\nБаланс: {user['balance']}{s['currency']} · оплатил всего: "
            f"{paid}{s['currency']}\nС нами с {core.fdate(user['created_at'])}"
            f"{' · 🚫 забанен' if user['banned'] else ''}")


async def admin_command(u: dict, cmd: str, arg: str, m: dict) -> None:
    uid = u["id"]
    say = lambda t: tg.safe("sendMessage", chat_id=uid, text=t, parse_mode="HTML")  # noqa: E731
    if cmd == "/admin":
        if not config.PUBLIC_URL:
            await say("Админка откроется, когда задан PUBLIC_URL (https-адрес Mini App).")
            return
        note = "\n\nДемо: можно всё посмотреть, сохранять изменения нельзя." if not core.is_admin(uid) else ""
        await tg.safe("sendMessage", chat_id=uid, parse_mode="HTML",
                      text=f"<b>Админка</b>\nКонструктор, клиенты, тарифы, кассы, панели и сайт.{note}",
                      reply_markup={"inline_keyboard": [[{"text": "Открыть админку", "style": "primary",
                                                          "web_app": {"url": config.PUBLIC_URL + "/?open=admin"}}]]})
        if core.is_admin(uid):
            await say(ADMIN_HELP)
    elif cmd == "/stats":
        day = db.now() - 86400
        await say(
            f"<b>За сутки</b>\nНовых: {await db.val('SELECT COUNT(*) FROM users WHERE created_at>?', day)}\n"
            f"Оплат: {await db.val('SELECT COUNT(*) FROM payments WHERE status=? AND paid_at>? AND method!=?', 'paid', day, 'balance')}"
            f" на {await db.val('SELECT COALESCE(SUM(amount),0) FROM payments WHERE status=? AND paid_at>? AND method!=?', 'paid', day, 'balance')}₽\n"
            f"Активных подписок: {await db.val('SELECT COUNT(DISTINCT user_id) FROM subs WHERE expire_at>?', db.now())}\n"
            f"Всего клиентов: {await db.val('SELECT COUNT(*) FROM users')}")
    elif cmd == "/user":
        user = await find_user(arg)
        await say(await user_card(user) if user else "Не нашёл такого клиента.")
    elif cmd in ("/give", "/balance"):
        parts = arg.split()
        user = await find_user(parts[0]) if parts else None
        if not user or len(parts) < 2 or not parts[1].lstrip("-").isdigit():
            await say(f"Формат: {cmd} 12345 30")
            return
        n = int(parts[1])
        if cmd == "/give":
            try:
                sub = await core.grant(user["id"], n)
            except Exception as e:  # noqa: BLE001
                await say(f"Панель не ответила: {html.escape(str(e))}")
                return
            await say(f"Готово: подписка до {core.fdate(sub['expire_at'])}.")
        else:
            await db.run("UPDATE users SET balance=balance+? WHERE id=?", n, user["id"])
            await say(f"Баланс изменён на {n}.")
        await db.log("admin", f"{cmd} {arg}", uid)
    elif cmd in ("/ban", "/unban"):
        user = await find_user(arg)
        if not user:
            await say("Не нашёл такого клиента.")
            return
        await db.run("UPDATE users SET banned=? WHERE id=?", int(cmd == "/ban"), user["id"])
        await say("Забанен." if cmd == "/ban" else "Разбанен.")
    elif cmd == "/emoji":
        src = m.get("reply_to_message") or m
        ids = [e["custom_emoji_id"] for e in (src.get("entities") or src.get("caption_entities") or [])
               if e.get("type") == "custom_emoji"]
        await say("\n".join(f"<code>{i}</code>" for i in ids) if ids else
                  "Ответь этой командой на сообщение с премиум-эмодзи.")
    elif cmd == "/update":
        data = await updates.latest(force=True)
        if data["error"]:
            await say(f"Сейчас стоит <b>{__version__}</b>. Проверить обновления не вышло: {data['error']}.")
        elif not data["has_update"]:
            await say(f"✅ Стоит последняя версия — <b>{__version__}</b>.")
        else:
            text = (f"🚀 Доступна <b>{data['latest']}</b> (сейчас {__version__})\n\n" +
                    "\n\n".join(updates.release_text(n) for n in data["notes"][:3]))
            kb = {"inline_keyboard": [[{"text": f"Обновить до {data['latest']}", "callback_data": "upd:go",
                                        "style": "primary"}]]} if updates.available() else None
            if not updates.available():
                text += "\n\nНа сервере: <code>faqvpn update</code>"
            await tg.safe("sendMessage", chat_id=uid, text=text[:4000], parse_mode="HTML", reply_markup=kb)
    elif cmd == "/control":
        from . import license
        if license.SERVER and uid == config.CONTROL_OWNER_ID and config.PUBLIC_URL:
            await tg.safe("sendMessage", chat_id=uid, parse_mode="HTML", text="<b>Пульт FAQ VPN</b>",
                          reply_markup={"inline_keyboard": [[{"text": "🛠 Открыть пульт", "web_app": {"url": config.PUBLIC_URL + "/?open=control"}}]]})
    elif cmd == "/community":
        from . import license
        await say(await community.setup_topics() if license.SERVER else "Эта команда только для проекта FAQ VPN.")
    elif cmd == "/news":
        await say(await community.post_news(arg) if arg else "Формат: /news текст новости")
    else:
        await say(ADMIN_HELP)
