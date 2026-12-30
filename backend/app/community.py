"""Чат сообщества: подключение, топики с правилами, новости и релизы от имени бота."""
import html
import logging

from . import config, db, settings, tg

log = logging.getLogger("community")

GENERAL = ("Общение", "Здесь болтаем обо всём: VPN-бизнес, опыт, вопросы друг другу.\n\n"
                      "• Уважаем друг друга, без оскорблений и политики\n• Без рекламы и ссылок на чужие сервисы\n"
                      "• Вопрос по установке — в «Установка», баг — в «Баги»: так ответ найдут и другие")
TOPICS = [
    ("news", "📣", "Новости и релизы", True,
     "Здесь выходят обновления, новые функции и важные объявления. Писать могут только админы — "
     "обсуждение в «Общении».\n\nВключи уведомления для этого топика, чтобы не пропустить релизы."),
    ("rules", "📌", "Правила и FAQ", True,
     "<b>Правила сообщества</b>\n\n1. Уважение. Без оскорблений, травли и политики.\n"
     "2. Без рекламы, спама и ссылок на чужие продукты.\n3. Каждый вопрос — в свой топик.\n"
     "4. Не публикуй токены, ключи касс, пароли и IP панелей. Скриншоты — с замазанными данными.\n"
     "5. Только законное использование. Мы делаем инструмент для бизнеса.\n\n"
     "<b>FAQ</b>\n• Что это? Бот + Mini App для продажи VPN-подписок на своей инфраструктуре.\n"
     "• Какие панели? Remnawave, 3x-ui, Marzban.\n• Где инструкция? В README репозитория и в топике «Установка».\n"
     "• Нашёл баг? Топик «Баги»: версия, что делал, что ожидал, что вышло, лог."),
    ("install", "🛠", "Установка и настройка", False,
     "Вопросы по установке и обновлению.\n\nЧтобы помогли быстрее, напиши: версию, ОС сервера, "
     "способ установки (Docker / вручную), что именно не работает и последние строки лога "
     "(<code>docker compose logs --tail 50</code>). Токены и пароли замазывай."),
    ("panels", "🧩", "Панели и интеграции", False,
     "Remnawave, 3x-ui, Marzban и всё, что связано с подключением панелей, сквадами, инбаундами и подписками."),
    ("payments", "💳", "Кассы и оплата", False,
     "Telegram Stars, Crypto Bot, ЮKassa и другие кассы: подключение, вебхуки, возвраты. "
     "Ключи касс не публикуем."),
    ("design", "🎨", "Дизайн и витрина ботов", False,
     "Показывай, как оформил свой бот и кабинет: темы, гифки, тексты, кнопки. Лучшие работы попадут в новости."),
    ("bugs", "🐞", "Баги", False,
     "Шаблон:\n<b>Версия:</b>\n<b>Что делал:</b>\n<b>Что ожидал:</b>\n<b>Что получилось:</b>\n<b>Лог / скрин:</b>\n\n"
     "Один баг — одно сообщение. Если уже есть похожий — поставь реакцию, это поднимет приоритет."),
    ("ideas", "💡", "Идеи и предложения", False,
     "Чего не хватает? Опиши идею и зачем она нужна твоим клиентам. Голосуй реакциями за чужие — "
     "самые популярные идеи берём в работу первыми."),
    ("blocks", "🛡", "Ноды и блокировки", False,
     "Опыт по стабильности нод: что работает у разных операторов, настройки Reality, мосты. "
     "Без IP и доменов своих серверов в открытом виде."),
]


async def on_member(upd: dict) -> None:
    chat, new, who = upd["chat"], upd["new_chat_member"], upd["from"]
    if chat["type"] != "supergroup" or who["id"] not in config.ADMIN_IDS:
        return
    if new["status"] in ("administrator", "member"):
        s = await settings.get()
        comm = s["community"]
        comm["chat_id"] = chat["id"]
        await settings.update({"community": comm})
        ok = new["status"] == "administrator" and new.get("can_manage_topics")
        text = (f"Чат «{html.escape(chat.get('title', ''))}» подключён как сообщество. "
                + ("Отправь /community — создам топики и правила." if ok else
                   "Дай боту права админа с «Управлением темами» и включи темы в чате, потом отправь /community."))
        await tg.safe("sendMessage", chat_id=who["id"], text=text)


async def _icons() -> dict:
    try:
        stickers = await tg.call("getForumTopicIconStickers")
        return {s.get("emoji"): s["custom_emoji_id"] for s in stickers}
    except tg.TgError:
        return {}


async def setup_topics() -> str:
    s = await settings.get()
    comm = s["community"]
    chat_id = comm.get("chat_id")
    if not chat_id:
        return "Сначала добавь бота в чат сообщества админом (с правом «Управление темами»)."
    icons, made = await _icons(), []
    topics = comm.get("topics") or {}
    try:
        await tg.safe("editGeneralForumTopic", chat_id=chat_id, name=f"💬 {GENERAL[0]}")
        await tg.call("sendMessage", chat_id=chat_id, text=f"<b>{GENERAL[0]}</b>\n\n{GENERAL[1]}", parse_mode="HTML")
        for key, emoji, name, closed, rules in TOPICS:
            if key in topics:
                continue
            params = {"chat_id": chat_id, "name": name}
            if icons.get(emoji):
                params["icon_custom_emoji_id"] = icons[emoji]
            t = await tg.call("createForumTopic", **params)
            tid = t["message_thread_id"]
            msg = await tg.call("sendMessage", chat_id=chat_id, message_thread_id=tid, parse_mode="HTML",
                                text=f"{emoji} <b>{name}</b>\n\n{rules}")
            await tg.safe("pinChatMessage", chat_id=chat_id, message_id=msg["message_id"], disable_notification=True)
            if closed:
                await tg.safe("closeForumTopic", chat_id=chat_id, message_thread_id=tid)
            topics[key] = tid
            made.append(name)
    except tg.TgError as e:
        comm["topics"] = topics
        await settings.update({"community": comm})
        return f"Остановился с ошибкой: {e.desc}. Проверь права бота (управление темами, закрепление) и что темы включены."
    comm["topics"] = topics
    await settings.update({"community": comm})
    from . import announce  # здесь, чтобы не было кругового импорта
    news = await announce.publish()
    tail = " Текущий релиз опубликован в «Новостях»." if news.startswith("Опубликовано") else ""
    return (("Готово, созданы топики: " + ", ".join(made)) if made else "Все топики уже есть.") + tail


async def post_news(text_html: str, media: str = "") -> str:
    s = await settings.get()
    comm = s["community"]
    tid = (comm.get("topics") or {}).get("news")
    if not comm.get("chat_id") or not tid:
        return "Топик новостей ещё не создан — отправь /community."
    try:
        await tg.call("sendMessage", chat_id=comm["chat_id"], message_thread_id=tid, text=text_html,
                      parse_mode="HTML", link_preview_options={"is_disabled": True})
    except tg.TgError as e:
        return f"Не отправилось: {e.desc}"
    await db.log("news", text_html[:200])
    return "Опубликовано в новостях."


def release_text(version: str, title: str, sections: dict[str, list[str]], repo: str = "") -> str:
    """Красивый пост о релизе: заголовок, разделы, ссылка на обновление."""
    icons = {"Новое": "✨", "Улучшено": "⚡️", "Исправлено": "🩹", "Важно": "⚠️"}
    parts = [f"🚀 <b>Proxima {html.escape(version)}</b>", f"<i>{html.escape(title)}</i>" if title else ""]
    for name, items in sections.items():
        if items:
            parts.append(f"\n{icons.get(name, '•')} <b>{html.escape(name)}</b>")
            parts += [f"— {html.escape(i)}" for i in items]
    parts.append("\n<b>Как обновиться</b>\nВ боте: /update → «Обновить». На сервере: <code>proxima update</code>")
    if repo:
        parts.append(f'\n<a href="{repo}/releases/tag/v{version}">Полный список изменений</a>')
    return "\n".join(p for p in parts if p != "")
