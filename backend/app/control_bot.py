"""Бот-пульт владельца проекта. Отдельный токен, отвечает только CONTROL_OWNER_ID.
Единственная задача — открыть приватный Mini App пульта. Больше ничего не делает."""
import logging

from . import config, tg

log = logging.getLogger("control_bot")


async def setup() -> None:
    me = await tg.call("getMe", token=config.CONTROL_BOT_TOKEN)
    await tg.call("setMyCommands", token=config.CONTROL_BOT_TOKEN,
                  commands=[{"command": "start", "description": "Открыть пульт"}])
    if config.PUBLIC_URL:
        await tg.call("setChatMenuButton", token=config.CONTROL_BOT_TOKEN,
                      menu_button={"type": "web_app", "text": "Пульт", "web_app": {"url": config.PUBLIC_URL + "/?open=control"}})
    log.info("control bot @%s ready", me.get("username"))


async def handle(update: dict) -> None:
    msg = update.get("message")
    if not msg or msg.get("chat", {}).get("type") != "private":
        return
    uid = msg["from"]["id"]
    if uid != config.CONTROL_OWNER_ID:
        await tg.call("sendMessage", token=config.CONTROL_BOT_TOKEN, chat_id=uid, text="Это приватный пульт.")
        return
    kb = None
    if config.PUBLIC_URL:
        kb = {"inline_keyboard": [[{"text": "🛠 Открыть пульт", "web_app": {"url": config.PUBLIC_URL + "/?open=control"}}]]}
    await tg.call("sendMessage", token=config.CONTROL_BOT_TOKEN, chat_id=uid, parse_mode="HTML",
                  text="<b>Пульт FAQ VPN</b>\nЛицензии, инфраструктура всех установок и рассылки владельцам.",
                  reply_markup=kb)


async def poll() -> None:
    """Отдельный long polling для токена пульта."""
    import asyncio

    import httpx
    await tg.call("deleteWebhook", token=config.CONTROL_BOT_TOKEN)
    offset = 0
    while True:
        try:
            r = await tg.client().get(f"https://api.telegram.org/bot{config.CONTROL_BOT_TOKEN}/getUpdates",
                                      params={"offset": offset, "timeout": 50, "allowed_updates": '["message"]'})
            updates = r.json().get("result", [])
        except (httpx.HTTPError, ValueError):
            await asyncio.sleep(3)
            continue
        for u in updates:
            offset = u["update_id"] + 1
            try:
                await handle(u)
            except Exception:  # noqa: BLE001
                log.exception("control update")
