"""Настройки владельца, системные тексты и стартовые экраны. Всё меняется в админке."""
import copy
import json

from . import db

DEFAULTS: dict = {
    "brand": "FAQ VPN",
    "tagline": "Свободный интернет в один тап",
    "currency": "₽",
    "support_url": "https://t.me/",
    "channel_url": "",
    "trial_enabled": True,
    "trial_days": 3,
    "trial_traffic_gb": 20,
    "trial_devices": 2,
    "ref_enabled": True,
    "ref_percent": 20,          # % от оплат приглашённого на баланс пригласившего
    "ref_welcome_days": 3,      # бонусные дни приглашённому к пробнику
    "reply_menu_button": True,  # постоянная кнопка «Главное меню» под полем ввода
    "stars_rate": 1.8,          # ₽ за одну звезду при оплате Stars
    "remind_days": [3, 1, 0],
    "remind_hours": [24, 12, 3],   # за сколько часов до конца напомнить
    "winback": {   # воронка возврата после окончания подписки
        "enabled": True,
        "steps": [
            {"after_h": 2, "percent": 0, "text": "Подписка закончилась, VPN отключён 😔\nВернуть доступ — минутное дело, все серверы на месте."},
            {"after_h": 24, "percent": 20, "ttl_h": 48, "text": "Скучаем! Держи <b>−{percent}%</b> на продление — только {ttl_h} часа."},
            {"after_h": 96, "percent": 35, "ttl_h": 48, "text": "Последнее предложение: <b>−{percent}%</b> на любой тариф. Потом цена станет обычной."},
            {"after_h": 336, "percent": 50, "ttl_h": 72, "text": "Мы всё ещё храним твою настройку. Вернись со скидкой <b>−{percent}%</b> — максимальной за всё время."},
        ],
    },
    "nya_app": True,            # предлагать nya первым на экране установки
    "theme": {"name": "lime", "accent": "", "logo": "", "sections": {
        "devices": True, "stats": True, "referral": True, "promo": True, "gifts": False,
        "support": True, "docs": True, "status": True}},
    "docs": {
        "terms": "<h2>Пользовательское соглашение</h2><p>Заполните текст в админке → Настройки → Документы.</p>",
        "privacy": "<h2>Политика конфиденциальности</h2><p>Заполните текст в админке → Настройки → Документы.</p>",
    },
    "status_page": [],
    "webhook_url": "",   # исходящий вебхук событий для интеграций (CRM, Sheets, n8n…)
    "home_banner": {"enabled": False, "title": "", "text": "", "button": "Выбрать", "action": "plans"},          # [{name, flag, state: ok|slow|down}] — показывается в Mini App
    "community": {"chat_id": 0, "topics": {}, "announce_releases": False},
    "site": {"domain": "", "server": "", "status": "", "log": ""},
}

TEXTS: dict = {
    "trial_ok": "🎁 Пробный период включён на <b>{days} дн.</b>\nОткрой кабинет и подключись за минуту.",
    "trial_used": "Пробный период уже был. Выбери тариф в кабинете — от {min_price}{currency} в месяц.",
    "trial_off": "Пробный период сейчас недоступен.",
    "paid_ok": "✅ Оплата прошла. Подписка активна до <b>{expire_date}</b>.",
    "topup_ok": "✅ Баланс пополнен на <b>{amount}{currency}</b>.",
    "expire_soon": "⏳ Подписка закончится через <b>{days_left} дн.</b> — {expire_date}. Продли, чтобы VPN не отключился.",
    "expire_today": "⚠️ Подписка заканчивается сегодня. Продли сейчас — займёт минуту.",
    "expire_hours": "⏳ Подписка закончится через <b>{hours_left} ч</b> — {expire_date}. Продли, чтобы VPN не отключился.",
    "expired": "Подписка закончилась, VPN отключён. Продлить можно в кабинете.",
    "banned": "Доступ ограничен. Напиши в поддержку, если это ошибка.",
    "ref_joined": "👋 По твоей ссылке пришёл новый друг. Когда он оплатит подписку, тебе начислится {percent}% на баланс.",
    "ref_reward": "💸 +{amount}{currency} на баланс за оплату друга.",
    "panel_error": "Сервер подписок сейчас не отвечает. Мы уже чиним — попробуй через пару минут.",
}

STATUS_LINES = {
    "has_sub": (
        "<b>Твоя подписка</b>\n"
        "📱 Устройств: {devices}\n"
        "📊 Трафик: {traffic_bar} {traffic_used} / {traffic_limit}\n"
        "⏳ До {expire_date} · осталось {days_left} дн."
    ),
    "no_sub": "Подписки пока нет. Пробный период — {trial_days} дн. бесплатно, без карты.",
    "expired": "Подписка закончилась {expire_date}. Продли — и всё снова заработает.",
}

DEFAULT_SCREENS = [
    {
        "key": "main", "title": "Главное меню", "system": 1, "sort": 0,
        "media_type": "animation", "media_path": "default/hello.mp4",
        "text": "<b>Привет, {name}!</b>\n\nДобро пожаловать в {brand}.\n\n{status_block}",
        "buttons": [
            [{"text": "Попробовать бесплатно", "action": "trial", "style": "success", "show": "trial_available"}],
            [{"text": "Личный кабинет", "action": "webapp", "value": "home", "style": "primary"}],
            [{"text": "Пригласить друга", "action": "screen", "value": "ref", "show": "ref_enabled"},
             {"text": "Помощь", "action": "screen", "value": "help"}],
        ],
    },
    {
        "key": "help", "title": "Помощь", "system": 0, "sort": 1, "media_type": "", "media_path": "",
        "text": "<b>Помощь</b>\n\nЕсли VPN не подключается — открой кабинет и нажми «Не работает VPN», "
                "там пошаговая проверка. Если не помогло, пиши в поддержку, отвечаем быстро.",
        "buttons": [
            [{"text": "Написать в поддержку", "action": "url", "value": "{support_url}"}],
            [{"text": "Документы", "action": "webapp", "value": "docs"},
             {"text": "Статус серверов", "action": "webapp", "value": "status"}],
            [{"text": "Назад", "action": "screen", "value": "main"}],
        ],
    },
    {
        "key": "ref", "title": "Пригласить друга", "system": 0, "sort": 2, "media_type": "", "media_path": "",
        "text": "<b>Приглашай друзей</b>\n\nДруг получает +{ref_welcome_days} дн. к пробнику, "
                "а ты — {ref_percent}% от каждой его оплаты на баланс.\n\n"
                "Твоя ссылка:\n<code>{ref_link}</code>\n\nПриглашено: {ref_count}",
        "buttons": [
            [{"text": "Поделиться ссылкой", "action": "share", "value": "{ref_link}", "style": "primary"}],
            [{"text": "Назад", "action": "screen", "value": "main"}],
        ],
    },
]

DEFAULT_PLANS = [
    {"name": "1 месяц", "days": 30, "price": 199, "traffic_gb": 0, "devices": 3, "badge": "", "sort": 0},
    {"name": "3 месяца", "days": 90, "price": 499, "traffic_gb": 0, "devices": 3, "badge": "−16%", "sort": 1},
    {"name": "6 месяцев", "days": 180, "price": 899, "traffic_gb": 0, "devices": 5, "badge": "Выгодно", "sort": 2},
    {"name": "12 месяцев", "days": 365, "price": 1590, "traffic_gb": 0, "devices": 5, "badge": "−33%", "sort": 3},
]


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


async def get() -> dict:
    return _merge(DEFAULTS, await db.kv_get("settings", {}))


async def update(patch: dict) -> dict:
    cur = await db.kv_get("settings", {})
    merged = _merge(cur, {k: v for k, v in patch.items() if k in DEFAULTS})
    await db.kv_set("settings", merged)
    return await get()


async def texts() -> dict:
    return {**TEXTS, **(await db.kv_get("texts", {}))}


async def status_lines() -> dict:
    return {**STATUS_LINES, **(await db.kv_get("status_lines", {}))}


async def seed() -> None:
    """Первый запуск: стартовые экраны и тарифы. Повторно ничего не перезаписывает."""
    if not await db.val("SELECT COUNT(*) FROM screens"):
        for s in DEFAULT_SCREENS:
            await db.run("INSERT INTO screens(key,title,text,media_type,media_path,buttons,sort,system) "
                         "VALUES(?,?,?,?,?,?,?,?)", s["key"], s["title"], s["text"], s["media_type"],
                         s["media_path"], json.dumps(s["buttons"], ensure_ascii=False), s["sort"], s["system"])
    if not await db.val("SELECT COUNT(*) FROM plans"):
        for p in DEFAULT_PLANS:
            await db.run("INSERT INTO plans(name,days,price,traffic_gb,devices,badge,sort) VALUES(?,?,?,?,?,?,?)",
                         p["name"], p["days"], p["price"], p["traffic_gb"], p["devices"], p["badge"], p["sort"])
    if not await db.val("SELECT COUNT(*) FROM panels"):
        await db.run("INSERT INTO panels(kind,name,url) VALUES('demo','Демо-панель','')")
