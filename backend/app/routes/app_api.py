"""API клиентского Mini App."""
from fastapi import APIRouter, Depends, HTTPException
from typing import Literal

from pydantic import BaseModel

from fastapi import Request

import re
from pathlib import Path

from fastapi.responses import FileResponse

from .. import cache, config, core, db, license, panels, payments, settings, tg
from .deps import fresh_user, tg_user

router = APIRouter(prefix="/api/app")

# Приложения для подключения. {url} — ссылка подписки (urlencoded подставит фронт).
APPS = [
    {"id": "nya", "name": "nya", "nya": True, "platforms": {
        "android": {"store": "https://play.google.com/store/apps/details?id=app.nya.nya"},
        "windows": {"store": "https://nyavpn.com"}, "linux": {"store": "https://nyavpn.com"}}},
    {"id": "happ", "name": "Happ", "platforms": {
        "ios": {"store": "https://apps.apple.com/app/id6504287215", "deeplink": "happ://add/{url}"},
        "android": {"store": "https://play.google.com/store/apps/details?id=com.happproxy",
                    "deeplink": "happ://add/{url}"},
        "macos": {"store": "https://apps.apple.com/app/id6504287215", "deeplink": "happ://add/{url}"},
        "windows": {"store": "https://github.com/Happ-proxy/happ-desktop/releases", "deeplink": "happ://add/{url}"}}},
    {"id": "v2raytun", "name": "v2RayTun", "platforms": {
        "ios": {"store": "https://apps.apple.com/app/id6476628951", "deeplink": "v2raytun://import/{url}"},
        "android": {"store": "https://play.google.com/store/apps/details?id=com.v2raytun.android",
                    "deeplink": "v2raytun://import/{url}"}}},
    {"id": "hiddify", "name": "Hiddify", "platforms": {
        "ios": {"store": "https://apps.apple.com/app/id6596777532", "deeplink": "hiddify://import/{url}"},
        "android": {"store": "https://play.google.com/store/apps/details?id=app.hiddify.com",
                    "deeplink": "hiddify://import/{url}"},
        "windows": {"store": "https://github.com/hiddify/hiddify-app/releases", "deeplink": "hiddify://import/{url}"},
        "macos": {"store": "https://github.com/hiddify/hiddify-app/releases", "deeplink": "hiddify://import/{url}"},
        "linux": {"store": "https://github.com/hiddify/hiddify-app/releases", "deeplink": "hiddify://import/{url}"}}},
    {"id": "streisand", "name": "Streisand", "platforms": {
        "ios": {"store": "https://apps.apple.com/app/id6450534064", "deeplink": "streisand://import/{url}"}}},
]


async def _offer_info(user_id: int) -> dict | None:
    o = await core.active_offer(user_id)
    return {"percent": o["percent"], "expires_at": o["expires_at"]} if o else None


def public_settings(s: dict) -> dict:
    keys = ("brand", "tagline", "currency", "support_url", "channel_url", "trial_enabled", "trial_days",
            "ref_enabled", "ref_percent", "ref_welcome_days", "theme", "status_page", "home_banner")
    return {k: s[k] for k in keys}


@router.get("/me")
async def me(user: dict = Depends(tg_user)):
    s = await settings.get()
    st = await core.sub_state(user["id"])
    bot = (await db.kv_get("bot_me", {})).get("username", "")
    apps = [a for a in APPS if s["nya_app"] or not a.get("nya")]
    plans = await db.all("SELECT id,name,days,price,traffic_gb,devices,badge FROM plans WHERE active=1 ORDER BY sort,id")
    return {
        "user": {"id": user["id"], "name": user["first_name"], "username": user["username"],
                 "balance": user["balance"], "ref_link": f"https://t.me/{bot}?start=ref_{user['id']}",
                 "trial_available": await core.trial_available(user)},
        "offer": await _offer_info(user["id"]),
        "sub": st, "settings": public_settings(s), "apps": apps, "plans": plans,
        "methods": await payments.enabled(), "bot": bot, "admin": core.is_admin(user["id"]),
        "demo": config.DEMO_MODE,
        "store": {"plans": license.public_plans(), "free_limit": license.FREE_LIMIT,
                  "methods": [{"id": "stars", "title": "Telegram Stars"}] + ([{"id": "demo", "title": "Тест"}] if core.is_admin(user["id"]) else []),
                  "mine": await db.all("SELECT key, plan, expires_at, bot_username, status FROM licenses WHERE owner_id=? "
                                       "ORDER BY created_at DESC", user["id"])} if license.SERVER else None,
    }


@router.post("/trial")
async def trial(user: dict = Depends(tg_user)):
    ok, text = await core.activate_trial(user)
    if not ok:
        raise HTTPException(400, text.replace("<b>", "").replace("</b>", ""))
    return {"ok": True}


class PromoIn(BaseModel):
    code: str


@router.post("/promo")
async def promo(body: PromoIn, user: dict = Depends(tg_user)):
    ok, text = await core.redeem_promo(body.code, user["id"])
    if not ok:
        raise HTTPException(400, text)
    p = await core.promo_check(body.code, user["id"])
    return {"ok": True, "text": text, "percent": p["value"] if p and p["kind"] == "percent" else 0}


class CheckoutIn(BaseModel):
    kind: Literal["plan", "topup", "license"] = "plan"
    license_plan: str = ""      # month | year | lifetime
    plan_id: int | None = None
    amount: int = 0             # для topup
    method: str
    promo: str = ""


@router.post("/checkout")
async def checkout(body: CheckoutIn, user: dict = Depends(tg_user)):
    s = await settings.get()
    if body.kind == "license":
        if not license.SERVER or body.license_plan not in license.PLANS:
            raise HTTPException(404, "Лицензии здесь не продаются")
        if body.method != "stars" and not (body.method == "demo" and core.is_admin(user["id"])):
            raise HTTPException(400, "Лицензия оплачивается через Telegram Stars")
        amount = license.plan_price(body.license_plan)
        pid = await core.create_payment(user["id"], amount, body.method, f"lic_{body.license_plan}")
        try:
            res = await payments.create(body.method, pid, amount, f"FAQ VPN — {license.PLANS[body.license_plan]['title']}", force=True)
        except payments.PayError as e:
            await db.run("UPDATE payments SET status='failed' WHERE id=?", pid)
            raise HTTPException(400, str(e)) from e
        return {"payment_id": pid, "amount": amount, **res}
    if body.kind == "plan" and not await core.last_sub(user["id"]) and not await license.can_accept_new_client():
        await core.notify_limit()
        raise HTTPException(400, core.LIMIT_TEXT)
    if body.kind == "plan":
        plan = await db.one("SELECT * FROM plans WHERE id=? AND active=1", body.plan_id)
        if not plan:
            raise HTTPException(404, "Тариф не найден")
        if body.method == "balance":
            ok, text = await core.buy_with_balance(user["id"], plan["id"], body.promo)
            if not ok:
                raise HTTPException(400, text)
            return {"paid": True}
        amount, promo_row = await core.price_for(plan, user["id"], body.promo)
        title = f"{s['brand']}: {plan['name']}"
    else:
        if not 50 <= body.amount <= 100000:
            raise HTTPException(400, "Сумма от 50 до 100 000")
        amount, promo_row, plan, title = body.amount, None, None, f"{s['brand']}: пополнение баланса"
    if body.method == "demo" and not (config.DEMO_MODE or core.is_admin(user["id"])):
        raise HTTPException(403, "Тестовая оплата выключена")
    if config.DEMO_MODE and license.SERVER and body.method != "demo":
        raise HTTPException(400, "Это демо — ключи VPN здесь ненастоящие, оплата только тестовая")
    if promo_row and not await core.use_promo(promo_row["code"], user["id"]):
        raise HTTPException(400, "Промокод уже использован")
    pid = await core.create_payment(user["id"], amount, body.method, "plan" if plan else "topup", plan["id"] if plan else None,
                                    promo_row["code"] if promo_row else None)
    try:
        res = await payments.create(body.method, pid, amount, title)
    except payments.PayError as e:
        await db.run("UPDATE payments SET status='failed' WHERE id=?", pid)
        if promo_row:
            await core.release_promo(promo_row["code"], user["id"])
        raise HTTPException(400, str(e)) from e
    return {"payment_id": pid, "amount": amount, **res}


@router.post("/pay/{pid}/demo")
async def pay_demo(pid: int, user: dict = Depends(tg_user)):
    pay = await db.one("SELECT * FROM payments WHERE id=? AND user_id=?", pid, user["id"])
    if not pay or pay["method"] != "demo":
        raise HTTPException(404, "Счёт не найден")
    if not (config.DEMO_MODE or core.is_admin(user["id"])) or not (await payments.conf()).get("demo", {}).get("enabled"):
        raise HTTPException(403, "Тестовая оплата выключена")
    await core.apply_paid(pid, "demo")
    return {"ok": True}


@router.get("/pay/{pid}")
async def pay_status(pid: int, user: dict = Depends(tg_user)):
    pay = await db.one("SELECT status FROM payments WHERE id=? AND user_id=?", pid, user["id"])
    if not pay:
        raise HTTPException(404, "Счёт не найден")
    return pay


@router.get("/history")
async def history(user: dict = Depends(tg_user)):
    return await db.all("SELECT p.id, p.amount, p.method, p.kind, p.paid_at, pl.name AS plan FROM payments p "
                        "LEFT JOIN plans pl ON pl.id=p.plan_id WHERE p.user_id=? AND p.status='paid' "
                        "ORDER BY p.id DESC LIMIT 50", user["id"])


async def _panel_sub(user_id: int):
    sub = await core.last_sub(user_id)
    if not sub or not sub["panel_uid"]:
        raise HTTPException(404, "Нет подписки")
    return sub, await panels.get(sub["panel_id"])


@router.get("/devices")
async def devices(user: dict = Depends(tg_user)):
    sub, p = await _panel_sub(user["id"])
    if "devices" not in p.FEATURES:
        return {"supported": False, "items": [], "limit": sub["devices"]}
    try:
        items = await p.devices(sub["panel_uid"])
    except panels.PanelError as e:
        raise HTTPException(502, "Сервер подписок не ответил") from e
    return {"supported": True, "items": items, "limit": sub["devices"]}


@router.delete("/devices/{hwid}")
async def device_delete(hwid: str, user: dict = Depends(tg_user)):
    sub, p = await _panel_sub(user["id"])
    try:
        await p.delete_device(sub["panel_uid"], hwid)
    except panels.PanelError as e:
        raise HTTPException(400, str(e)) from e
    return {"ok": True}


@router.get("/ref")
async def ref(user: dict = Depends(tg_user)):
    u = await fresh_user(user["id"])
    invited = await db.val("SELECT COUNT(*) FROM users WHERE ref_by=?", u["id"])
    paid = await db.val("SELECT COUNT(DISTINCT p.user_id) FROM payments p JOIN users x ON x.id=p.user_id "
                        "WHERE x.ref_by=? AND p.status='paid' AND p.method!='balance'", u["id"])
    spent = await db.val("SELECT COALESCE(SUM(p.amount),0) FROM payments p JOIN users x ON x.id=p.user_id "
                         "WHERE x.ref_by=? AND p.status='paid' AND p.method!='balance' AND p.kind NOT LIKE 'lic_%'", u["id"])
    s = await settings.get()
    return {"invited": invited, "paid": paid, "earned": spent * s["ref_percent"] // 100}


@router.get("/docs/{name}")
async def docs(name: str):
    s = await settings.get()
    if name not in s["docs"]:
        raise HTTPException(404)
    return {"html": s["docs"][name]}


# ---------- сервер лицензий ----------
public = APIRouter()


@public.post("/api/license/free")
async def license_free(request: Request):
    """Выдать бесплатный ключ по подписанному initData любого пользователя основного демо-бота."""
    if not license.SERVER:
        raise HTTPException(404)
    ip = request.client.host if request.client else "?"
    if await cache.hit(f"free:{ip}", 60, 10):
        raise HTTPException(429, "Слишком часто")
    u = tg.check_init_data(request.headers.get("x-init-data", ""))
    if not u:
        raise HTTPException(401)
    lic = await license.issue_free(u["id"])
    return {"key": lic["key"], "plan": lic["plan"]}


@public.get("/api/dist/{name}")
async def dist(name: str, request: Request):
    """Отдать сборку только по валидному ключу (в заголовке X-License-Key, не в URL). Иначе 403."""
    if not license.SERVER:
        raise HTTPException(404)
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+", name) or ".." in name:
        raise HTTPException(400)
    ip = request.client.host if request.client else "?"
    if await cache.hit(f"dist:{ip}", 60, 30):
        raise HTTPException(429, "Слишком часто")
    key = request.headers.get("x-license-key", "").strip().upper()
    if not await license.key_can_download(key):
        raise HTTPException(403, "Нужен действующий ключ FAQ VPN")
    path = Path(license.DIST_DIR) / name
    if not path.is_file():
        raise HTTPException(404, "Сборка не найдена")
    await db.run("UPDATE licenses SET last_check=? WHERE key=?", db.now(), key)
    return FileResponse(path, filename=name)


@public.post("/api/license/check")
async def license_check(request: Request):
    if not license.SERVER:
        raise HTTPException(404)
    ip = request.client.host if request.client else "?"
    if await cache.hit(f"lic:{ip}", 60, 20):
        raise HTTPException(429, "Слишком часто")
    try:
        body = await request.json()
    except ValueError as e:
        raise HTTPException(400) from e
    return await license.answer(body if isinstance(body, dict) else {})
