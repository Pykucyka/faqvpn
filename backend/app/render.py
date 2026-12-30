"""Экраны конструктора → сообщения Telegram: подстановка переменных, условия показа кнопок, медиа."""
import html
import json
import re
from pathlib import Path
from urllib.parse import quote

from . import config, core, db, settings, tg

VAR = re.compile(r"\{([a-z_]+)\}")
MEDIA_METHOD = {"photo": ("sendPhoto", "photo"), "animation": ("sendAnimation", "animation"),
                "video": ("sendVideo", "video")}
SHOW_RULES = {
    "always": "Всегда", "has_sub": "Есть активная подписка", "no_sub": "Нет активной подписки",
    "trial_available": "Доступен пробник", "expired": "Подписка закончилась", "ref_enabled": "Включена партнёрка",
    "admin": "Только админам",
}
VARIABLES = {
    "name": "Имя клиента", "brand": "Название сервиса", "status_block": "Блок статуса подписки (меняется сам)",
    "days_left": "Дней осталось", "expire_date": "Дата окончания", "traffic_bar": "Полоса трафика",
    "traffic_used": "Израсходовано", "traffic_limit": "Лимит трафика", "devices": "Лимит устройств",
    "plan": "Тариф", "balance": "Баланс", "currency": "Валюта", "ref_link": "Реферальная ссылка",
    "ref_count": "Приглашено друзей", "ref_percent": "% партнёрки", "ref_welcome_days": "Бонус другу, дн.",
    "trial_days": "Дней пробника", "support_url": "Ссылка поддержки", "user_id": "Telegram ID",
}


def fill(text: str, ctx: dict) -> str:
    return VAR.sub(lambda m: str(ctx[m.group(1)]) if m.group(1) in ctx else m.group(0), text)


async def context(user: dict, live: bool = True) -> dict:
    s = await settings.get()
    st = await core.sub_state(user["id"], live=live)
    bot = (await db.kv_get("bot_me", {})).get("username", "")
    ctx = {
        "name": html.escape(user.get("first_name") or "друг"), "brand": html.escape(s["brand"]),
        "balance": user.get("balance", 0), "currency": s["currency"], "user_id": user["id"],
        "ref_link": f"https://t.me/{bot}?start=ref_{user['id']}",
        "ref_count": await db.val("SELECT COUNT(*) FROM users WHERE ref_by=?", user["id"]),
        "ref_percent": s["ref_percent"], "ref_welcome_days": s["ref_welcome_days"], "trial_days": s["trial_days"],
        "support_url": s["support_url"], "days_left": 0, "expire_date": "—", "traffic_bar": "", "traffic_used": "0",
        "traffic_limit": "∞", "devices": "—", "plan": "",
    }
    if st["status"] != "none":
        ctx.update(days_left=st["days_left"], expire_date=st["expire_date"], devices=st["devices"] or "∞",
                   plan=html.escape(st["plan"]), traffic_bar=core.bar(st["used"], st["limit"]),
                   traffic_used=core.fbytes(st["used"]), traffic_limit=core.fbytes(st["limit"]) if st["limit"] else "∞")
    lines = await settings.status_lines()
    key = {"active": "has_sub", "expired": "expired"}.get(st["status"], "no_sub")
    ctx["status_block"] = fill(lines[key], ctx)
    ctx["_state"] = st["status"]
    ctx["_trial"] = await core.trial_available(user)
    ctx["_ref"] = s["ref_enabled"]
    return ctx


def visible(rule: str, ctx: dict, uid: int) -> bool:
    return {
        "has_sub": ctx["_state"] == "active", "no_sub": ctx["_state"] != "active",
        "trial_available": ctx["_trial"], "expired": ctx["_state"] == "expired", "ref_enabled": ctx["_ref"],
        "admin": core.is_admin(uid),
    }.get(rule or "always", True)


def button(b: dict, ctx: dict) -> dict | None:
    text, act, val = fill(b.get("text", ""), ctx), b.get("action"), fill(b.get("value", "") or "", ctx)
    out: dict = {"text": text}
    if act == "webapp":
        if not config.PUBLIC_URL:
            return None
        out["web_app"] = {"url": f"{config.PUBLIC_URL}/?open={quote(val or 'home')}"}
    elif act == "url":
        if not val.startswith(("https://", "http://", "tg://")):
            return None
        out["url"] = val
    elif act == "share":
        out["url"] = f"https://t.me/share/url?url={quote(val)}&text={quote(ctx['brand'] + ' — попробуй, работает')}"
    elif act == "screen":
        out["callback_data"] = f"s:{val}"[:64]
    elif act == "trial":
        out["callback_data"] = "trial"
    else:
        return None
    if b.get("style") in ("primary", "success", "danger"):
        out["style"] = b["style"]
    if b.get("icon"):
        out["icon_custom_emoji_id"] = str(b["icon"])
    return out


def keyboard(rows: list, ctx: dict, uid: int) -> dict | None:
    out = []
    for row in rows:
        r = [x for x in (button(b, ctx) for b in row if visible(b.get("show", "always"), ctx, uid)) if x]
        if r:
            out.append(r)
    return {"inline_keyboard": out} if out else None


def media_file(path: str) -> Path | None:
    if not path:
        return None
    p = (config.MEDIA_DIR / path).resolve()
    if config.MEDIA_DIR.resolve() in p.parents and p.is_file():
        return p
    return None


async def build(key: str, user: dict) -> dict | None:
    scr = await db.one("SELECT * FROM screens WHERE key=?", key)
    if not scr:
        return None
    ctx = await context(user)
    text = fill(scr["text"], ctx)
    media = scr["media_type"] if scr["media_type"] in MEDIA_METHOD and (
        scr["media_file_id"] or media_file(scr["media_path"])) else ""
    if media and len(re.sub(r"<[^>]+>", "", text)) > 1024:
        media = ""  # подпись к медиа ограничена 1024 символами — шлём текстом
    return {"key": key, "text": text, "media": media, "file_id": scr["media_file_id"], "path": scr["media_path"],
            "markup": keyboard(json.loads(scr["buttons"]), ctx, user["id"])}


def _file_id(msg: dict, media: str) -> str:
    if media == "photo":
        return msg["photo"][-1]["file_id"]
    return (msg.get(media) or msg.get("document") or {}).get("file_id", "")


async def send(chat_id: int, view: dict) -> dict | None:
    if view["media"]:
        method, field = MEDIA_METHOD[view["media"]]
        common = {"chat_id": chat_id, "caption": view["text"], "parse_mode": "HTML", "reply_markup": view["markup"]}
        if view["file_id"]:
            try:
                return await tg.call(method, **{field: view["file_id"]}, **common)
            except tg.TgError:
                pass  # file_id протух (сменили токен) — загрузим заново
        p = media_file(view["path"])
        if p:
            msg = await tg.call_file(method, field, p, **common)
            fid = _file_id(msg, view["media"])
            if fid:
                await db.run("UPDATE screens SET media_file_id=? WHERE key=?", fid, view["key"])
            return msg
    return await tg.call("sendMessage", chat_id=chat_id, text=view["text"], parse_mode="HTML",
                         reply_markup=view["markup"], link_preview_options={"is_disabled": True})


async def show(chat_id: int, key: str, user: dict, edit_msg: dict | None = None) -> None:
    """Показать экран. При навигации правим то же сообщение — чат не засоряется."""
    view = await build(key, user) or await build("main", user)
    if not view:
        return
    if edit_msg:
        mid = edit_msg["message_id"]
        old_media = any(k in edit_msg for k in ("photo", "animation", "video", "document"))
        if old_media and view["media"] and view["file_id"]:
            media = {"type": view["media"], "media": view["file_id"], "caption": view["text"], "parse_mode": "HTML"}
            if await tg.safe("editMessageMedia", chat_id=chat_id, message_id=mid, media=media,
                             reply_markup=view["markup"]) is not None:
                return
        elif not old_media and not view["media"]:
            try:
                await tg.call("editMessageText", chat_id=chat_id, message_id=mid, text=view["text"],
                              parse_mode="HTML", reply_markup=view["markup"],
                              link_preview_options={"is_disabled": True})
                return
            except tg.TgError as e:
                if "not modified" in e.desc:
                    return
        await tg.safe("deleteMessage", chat_id=chat_id, message_id=mid)
    else:
        old = await db.kv_get(f"menu:{chat_id}")
        if old:
            await tg.safe("deleteMessage", chat_id=chat_id, message_id=old)
    msg = await send(chat_id, view)
    if msg:
        await db.kv_set(f"menu:{chat_id}", msg["message_id"])
