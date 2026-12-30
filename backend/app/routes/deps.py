from fastapi import Header, HTTPException, Request

from .. import config, core, db, tg


async def tg_user(x_init_data: str = Header(default="")) -> dict:
    u = tg.check_init_data(x_init_data)
    if not u:
        raise HTTPException(401, "Открой кабинет из Telegram")
    user, _ = await core.upsert_user(u, u.get("_start", ""))
    if user["banned"]:
        raise HTTPException(403, "Доступ ограничен")
    return user


def _admin_user(x_init_data: str) -> dict:
    u = tg.check_init_data(x_init_data)
    if not u:
        raise HTTPException(401, "Открой админку из Telegram")
    if core.is_admin(u["id"]):
        return {**u, "readonly": False}
    if config.DEMO_MODE:
        return {**u, "readonly": True}
    raise HTTPException(403, "Нет доступа")


async def admin(request: Request, x_init_data: str = Header(default="")) -> dict:
    """Админ — всё; гость демо — только чтение (любой не-GET отклоняется)."""
    u = _admin_user(x_init_data)
    if u["readonly"] and request.method != "GET":
        raise HTTPException(403, "Это демо: смотреть можно всё, сохранять нельзя")
    return u


async def admin_preview(x_init_data: str = Header(default="")) -> dict:
    """Превью экрана себе в бота — разрешено и гостям демо (шлётся только им самим)."""
    return _admin_user(x_init_data)


def mask_name(name: str | None) -> str:
    return (name or "?")[:1] + "•••"


def mask_id(uid) -> str:
    s = str(uid or "")
    return s[:2] + "•••" + s[-2:] if len(s) > 4 else "•••"


async def fresh_user(uid: int) -> dict:
    return await db.one("SELECT * FROM users WHERE id=?", uid)
