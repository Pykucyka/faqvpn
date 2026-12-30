"""API админки. В демо-режиме чужим доступно только чтение, секреты скрыты."""
import json
import re
import secrets
import time

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel

from .. import __version__, community, config, core, db, license, panels, payments, render, settings, site, updates
from .deps import admin, admin_preview, mask_id, mask_name

router = APIRouter(prefix="/api/admin")
DAY = 86400


# ---------- дашборд ----------
@router.get("/dashboard")
async def dashboard(a: dict = Depends(admin)):
    t = db.now()
    start = t - 29 * DAY
    rows = await db.all("SELECT date(paid_at,'unixepoch','localtime') d, SUM(amount) s, COUNT(*) c FROM payments "
                        "WHERE status='paid' AND method!='balance' AND paid_at>? GROUP BY d", start - DAY)
    joins = await db.all("SELECT date(created_at,'unixepoch','localtime') d, COUNT(*) c FROM users "
                         "WHERE created_at>? GROUP BY d", start - DAY)
    by_day = {r["d"]: r for r in rows}
    jd = {r["d"]: r["c"] for r in joins}
    series = []
    for i in range(30):
        d = time.strftime("%Y-%m-%d", time.localtime(start + i * DAY))
        series.append({"d": d, "revenue": (by_day.get(d) or {}).get("s") or 0, "joins": jd.get(d, 0)})
    total_users = await db.val("SELECT COUNT(*) FROM users")
    trials = await db.val("SELECT COUNT(*) FROM users WHERE trial_used=1")
    payers = await db.val("SELECT COUNT(DISTINCT user_id) FROM payments WHERE status='paid' AND method!='balance'")
    week_rev = await db.val("SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='paid' AND method!='balance' AND paid_at>?", t - 7 * DAY)
    prev_week = await db.val("SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='paid' AND method!='balance' AND paid_at BETWEEN ? AND ?", t - 14 * DAY, t - 7 * DAY)
    paid_cnt = await db.val("SELECT COUNT(*) FROM payments WHERE status='paid' AND method!='balance'")
    # сводка панели (онлайн, трафик) — best-effort, не роняет дашборд
    pstats = None
    try:
        pstats = await (await panels.default()).system_stats()
    except Exception:  # noqa: BLE001
        pstats = None
    active = await db.val("SELECT COUNT(DISTINCT user_id) FROM subs WHERE expire_at>?", t)
    return {
        "panel": pstats,
        "revenue_week": week_rev, "revenue_week_prev": prev_week,
        "arpu": round((await db.val("SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='paid' AND method!='balance'")) / payers) if payers else 0,
        "avg_check": round(await db.val("SELECT COALESCE(AVG(amount),0) FROM payments WHERE status='paid' AND method!='balance'")) if paid_cnt else 0,
        "users": total_users,
        "active": active,
        "trials_active": await db.val("SELECT COUNT(DISTINCT user_id) FROM subs WHERE expire_at>? AND is_trial=1", t),
        "active_paid": await db.val("SELECT COUNT(DISTINCT user_id) FROM subs WHERE expire_at>? AND is_trial=0", t),
        "today_revenue": await db.val("SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='paid' "
                                      "AND method!='balance' AND paid_at>?", t - DAY),
        "month_revenue": sum(s["revenue"] for s in series),
        "today_joins": await db.val("SELECT COUNT(*) FROM users WHERE created_at>?", t - DAY),
        "expiring_3d": await db.val("SELECT COUNT(DISTINCT user_id) FROM subs WHERE expire_at BETWEEN ? AND ?",
                                    t, t + 3 * DAY),
        "trial_conversion": round(payers / trials * 100, 1) if trials else 0,
        "payers": payers, "series": series,
        "setup": await _setup(),
        "license": {**(await license.status()), "clients": await license.active_clients(), "server": license.SERVER},
        "log": _mask_log(await db.all("SELECT at, kind, user_id, text FROM log ORDER BY id DESC LIMIT 30"), a),
        "readonly": a["readonly"], "demo": config.DEMO_MODE,
    }


async def _setup() -> dict:
    """Чек-лист запуска для нового владельца."""
    saved = await db.kv_get("settings", {})
    conf = await payments.conf()
    main = await db.one("SELECT text, media_path FROM screens WHERE key='main'") or {}
    default_main = settings.DEFAULT_SCREENS[0]
    return {
        "panel": bool(await db.val("SELECT COUNT(*) FROM panels WHERE active=1 AND kind!='demo'")),
        "kassa": any(v.get("enabled") for k, v in conf.items() if k != "demo"),
        "brand": "brand" in saved,
        "screen": main.get("text") != default_main["text"] or main.get("media_path") != default_main["media_path"],
        "support": saved.get("support_url", "https://t.me/").rstrip("/") not in ("https://t.me", ""),
    }


def _mask_log(rows: list[dict], a: dict) -> list[dict]:
    if not a["readonly"]:
        return rows
    return [{"at": r["at"], "kind": r["kind"], "user_id": None, "text": ""} for r in rows]


def _mask_user(u: dict, a: dict) -> dict:
    """Гостю демо — без чужих имён, ников и ID: в демо-боте это настоящие посетители."""
    if not a["readonly"]:
        return u
    return {**u, "first_name": mask_name(u.get("first_name")), "username": None, "id": 0, "id_masked": mask_id(u["id"]),
            "note": None, "ref_by": mask_id(u["ref_by"]) if u.get("ref_by") else None}


# ---------- клиенты ----------
@router.get("/users")
async def users(q: str = "", filter: str = "all", page: int = 0, a: dict = Depends(admin)):  # noqa: A002
    where, args = ["1=1"], []
    t = db.now()
    if q:
        if q.lstrip("@").isdigit():
            where.append("u.id=?")
            args.append(int(q.lstrip("@")))
        else:
            where.append("(u.username LIKE ? OR u.first_name LIKE ?)")
            args += [f"%{q.lstrip('@')}%"] * 2
    cond = {
        "active": "s.expire_at>{t}", "expired": "s.expire_at<={t}", "trial": "s.is_trial=1 AND s.expire_at>{t}",
        "none": "s.id IS NULL", "banned": "u.banned=1",
    }.get(filter)
    if cond:
        where.append(cond.format(t=t))
    sql = ("SELECT u.id, u.username, u.first_name, u.balance, u.banned, u.created_at, u.last_seen, "
           "s.expire_at, s.is_trial, s.plan_id FROM users u LEFT JOIN subs s ON s.id = "
           "(SELECT id FROM subs WHERE user_id=u.id ORDER BY id DESC LIMIT 1) WHERE " + " AND ".join(where) +
           " ORDER BY u.created_at DESC LIMIT 50 OFFSET ?")
    if a["readonly"] and q:
        return {"items": [], "total": 0}  # гостю демо поиск по чужим данным не даём
    return {"items": [_mask_user(u, a) for u in await db.all(sql, *args, page * 50)],
            "total": await db.val("SELECT COUNT(*) FROM users u LEFT JOIN subs s ON s.id = (SELECT id FROM subs "
                                  "WHERE user_id=u.id ORDER BY id DESC LIMIT 1) WHERE " + " AND ".join(where), *args)}


@router.get("/users/{uid}")
async def user(uid: int, a: dict = Depends(admin)):
    if a["readonly"] and uid != a["id"]:
        raise HTTPException(403, "В демо карточки клиентов скрыты — открой свою через «Обзор»")
    u = await db.one("SELECT * FROM users WHERE id=?", uid)
    if not u:
        raise HTTPException(404, "Нет такого клиента")
    sub = await core.sub_state(uid)
    pays = await db.all("SELECT * FROM payments WHERE user_id=? ORDER BY id DESC LIMIT 30", uid)
    if a["readonly"]:
        sub.pop("sub_url", None)
        pays = [{**p, "ext_id": None, "promo": None} for p in pays]
    return {"user": _mask_user(u, a), "sub": sub, "payments": pays,
            "refs": await db.val("SELECT COUNT(*) FROM users WHERE ref_by=?", uid),
            "log": _mask_log(await db.all("SELECT at, kind, NULL AS user_id, text FROM log WHERE user_id=? "
                                          "ORDER BY id DESC LIMIT 30", uid), a)}


class UserAction(BaseModel):
    days: int = 0
    balance: int = 0
    banned: bool | None = None
    note: str | None = None
    message: str = ""


@router.post("/users/{uid}")
async def user_action(uid: int, body: UserAction, a: dict = Depends(admin)):
    if not await db.one("SELECT 1 FROM users WHERE id=?", uid):
        raise HTTPException(404, "Нет такого клиента")
    if body.days:
        try:
            await core.grant(uid, body.days)
        except panels.PanelError as e:
            raise HTTPException(502, f"Панель: {e}") from e
    if body.balance:
        await db.run("UPDATE users SET balance=balance+? WHERE id=?", body.balance, uid)
    if body.banned is not None:
        await db.run("UPDATE users SET banned=? WHERE id=?", int(body.banned), uid)
    if body.note is not None:
        await db.run("UPDATE users SET note=? WHERE id=?", body.note[:500], uid)
    if body.message:
        from .. import tg
        await tg.safe("sendMessage", chat_id=uid, text=body.message[:4000], parse_mode="HTML")
    await db.log("admin", f"{a['id']}: " + ", ".join(body.model_dump(exclude_defaults=True)), uid)
    return await user(uid, a)


# ---------- конструктор ----------
@router.get("/screens")
async def screens(a: dict = Depends(admin)):
    rows = await db.all("SELECT * FROM screens ORDER BY sort, key")
    for r in rows:
        r["buttons"] = json.loads(r["buttons"])
        r["media_url"] = f"/media/{r['media_path']}" if r["media_path"] else ""
    return {"items": rows, "variables": render.VARIABLES, "show_rules": render.SHOW_RULES,
            "status_lines": await settings.status_lines()}


class ScreenIn(BaseModel):
    title: str
    text: str
    buttons: list
    media_type: str = ""
    sort: int = 0


@router.put("/screens/{key}")
async def screen_save(key: str, body: ScreenIn, a: dict = Depends(admin)):
    if not re.fullmatch(r"[a-z0-9_]{1,32}", key):
        raise HTTPException(400, "Ключ экрана: латиница, цифры, _")
    for row in body.buttons:
        if not isinstance(row, list) or len(row) > 4:
            raise HTTPException(400, "В ряду не больше 4 кнопок")
        for b in row:
            if not str(b.get("text", "")).strip():
                raise HTTPException(400, "У кнопки нет текста")
            if b.get("action") == "screen" and b.get("value") and not await db.one(
                    "SELECT 1 FROM screens WHERE key=?", b["value"]) and b["value"] != key:
                raise HTTPException(400, f"Экрана «{b['value']}» нет")
    exists = await db.one("SELECT 1 FROM screens WHERE key=?", key)
    btn = json.dumps(body.buttons, ensure_ascii=False)
    mt = body.media_type if body.media_type in ("", "photo", "animation", "video") else ""
    if exists:
        await db.run("UPDATE screens SET title=?, text=?, buttons=?, media_type=?, sort=? WHERE key=?",
                     body.title[:64], body.text[:4096], btn, mt, body.sort, key)
    else:
        await db.run("INSERT INTO screens(key,title,text,buttons,media_type,sort) VALUES(?,?,?,?,?,?)",
                     key, body.title[:64], body.text[:4096], btn, mt, body.sort)
    return {"ok": True}


@router.delete("/screens/{key}")
async def screen_delete(key: str, a: dict = Depends(admin)):
    row = await db.one("SELECT system FROM screens WHERE key=?", key)
    if not row or row["system"]:
        raise HTTPException(400, "Главный экран удалить нельзя")
    await db.run("DELETE FROM screens WHERE key=?", key)
    return {"ok": True}


MEDIA_TYPES = {"image/jpeg": ("photo", ".jpg"), "image/png": ("photo", ".png"), "image/webp": ("photo", ".webp"),
               "image/gif": ("animation", ".gif"), "video/mp4": ("animation", ".mp4")}


@router.post("/screens/{key}/media")
async def screen_media(key: str, file: UploadFile = File(...), a: dict = Depends(admin)):
    if not await db.one("SELECT 1 FROM screens WHERE key=?", key):
        raise HTTPException(404, "Сначала сохрани экран")
    kind = MEDIA_TYPES.get(file.content_type or "")
    if not kind:
        raise HTTPException(400, "Подходят JPG, PNG, WEBP, GIF и MP4")
    data = await file.read(20 * 1024 * 1024 + 1)
    if len(data) > 20 * 1024 * 1024:
        raise HTTPException(400, "Файл больше 20 МБ")
    name = f"screens/{key}-{secrets.token_hex(4)}{kind[1]}"
    path = config.MEDIA_DIR / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    await db.run("UPDATE screens SET media_type=?, media_path=?, media_file_id='' WHERE key=?", kind[0], name, key)
    return {"media_type": kind[0], "media_url": f"/media/{name}"}


@router.delete("/screens/{key}/media")
async def screen_media_delete(key: str, a: dict = Depends(admin)):
    await db.run("UPDATE screens SET media_type='', media_path='', media_file_id='' WHERE key=?", key)
    return {"ok": True}


@router.post("/screens/{key}/preview")
async def screen_preview(key: str, a: dict = Depends(admin_preview)):
    """Прислать экран себе в бота — как его увидит клиент."""
    u = await db.one("SELECT * FROM users WHERE id=?", a["id"])
    if not u:
        raise HTTPException(400, "Сначала нажми /start в боте")
    await render.show(a["id"], key, u)
    return {"ok": True}


class StatusLinesIn(BaseModel):
    lines: dict


@router.put("/status_lines")
async def status_lines(body: StatusLinesIn, a: dict = Depends(admin)):
    await db.kv_set("status_lines", {k: v for k, v in body.lines.items() if k in settings.STATUS_LINES})
    return {"ok": True}


# ---------- тексты и настройки ----------
@router.get("/texts")
async def texts(a: dict = Depends(admin)):
    return {"texts": await settings.texts(), "defaults": settings.TEXTS}


@router.put("/texts")
async def texts_save(body: dict, a: dict = Depends(admin)):
    await db.kv_set("texts", {k: str(v)[:4000] for k, v in body.items() if k in settings.TEXTS})
    return {"ok": True}


@router.get("/settings")
async def settings_get(a: dict = Depends(admin)):
    s = await settings.get()
    if a["readonly"]:
        s["site"] = {"domain": "", "server": "", "status": "", "log": ""}
        s["community"] = {"chat_id": 0, "topics": {}}
    return s


@router.put("/settings")
async def settings_put(body: dict, a: dict = Depends(admin)):
    body.pop("community", None)
    body.pop("site", None)
    return await settings.update(body)


@router.post("/logo")
async def logo(file: UploadFile = File(...), a: dict = Depends(admin)):
    if file.content_type not in ("image/png", "image/jpeg", "image/webp", "image/svg+xml"):
        raise HTTPException(400, "Логотип: PNG, JPG, WEBP или SVG")
    data = await file.read(2 * 1024 * 1024 + 1)
    if len(data) > 2 * 1024 * 1024:
        raise HTTPException(400, "Логотип больше 2 МБ")
    ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/svg+xml": ".svg"}[file.content_type]
    name = f"brand/logo-{secrets.token_hex(4)}{ext}"
    (config.MEDIA_DIR / "brand").mkdir(parents=True, exist_ok=True)
    (config.MEDIA_DIR / name).write_bytes(data)
    s = await settings.get()
    theme = {**s["theme"], "logo": f"/media/{name}"}
    await settings.update({"theme": theme})
    return {"logo": theme["logo"]}


# ---------- тарифы и промокоды ----------
class PlanIn(BaseModel):
    name: str
    days: int
    price: int
    traffic_gb: int = 0
    devices: int = 3
    badge: str = ""
    sort: int = 0
    active: bool = True


@router.get("/plans")
async def plans(a: dict = Depends(admin)):
    return await db.all("SELECT * FROM plans ORDER BY sort, id")


@router.post("/plans")
async def plan_add(body: PlanIn, a: dict = Depends(admin)):
    if body.days <= 0 or body.price <= 0:
        raise HTTPException(400, "Дни и цена должны быть больше нуля")
    await db.run("INSERT INTO plans(name,days,price,traffic_gb,devices,badge,sort,active) VALUES(?,?,?,?,?,?,?,?)",
                 body.name[:40], body.days, body.price, body.traffic_gb, body.devices, body.badge[:16], body.sort,
                 int(body.active))
    return await plans(a)


@router.put("/plans/{pid}")
async def plan_save(pid: int, body: PlanIn, a: dict = Depends(admin)):
    await db.run("UPDATE plans SET name=?, days=?, price=?, traffic_gb=?, devices=?, badge=?, sort=?, active=? "
                 "WHERE id=?", body.name[:40], body.days, body.price, body.traffic_gb, body.devices, body.badge[:16],
                 body.sort, int(body.active), pid)
    return await plans(a)


@router.delete("/plans/{pid}")
async def plan_delete(pid: int, a: dict = Depends(admin)):
    used = await db.val("SELECT COUNT(*) FROM subs WHERE plan_id=?", pid)
    if used:
        await db.run("UPDATE plans SET active=0 WHERE id=?", pid)  # история оплат ссылается на тариф — прячем
    else:
        await db.run("DELETE FROM plans WHERE id=?", pid)
    return await plans(a)


class PromoIn(BaseModel):
    code: str = ""
    kind: str
    value: int
    uses: int = 1
    days_valid: int = 0


@router.get("/promos")
async def promos(a: dict = Depends(admin)):
    rows = await db.all("SELECT * FROM promos ORDER BY created_at DESC LIMIT 200")
    return [{**r, "code": r["code"][:2] + "••••"} for r in rows] if a["readonly"] else rows


@router.post("/promos")
async def promo_add(body: PromoIn, a: dict = Depends(admin)):
    if body.kind not in ("days", "percent", "balance") or body.value <= 0:
        raise HTTPException(400, "Тип: дни, скидка или баланс; значение больше нуля")
    if body.kind == "percent" and body.value > 95:
        raise HTTPException(400, "Скидка не больше 95%")
    code = (body.code.strip().upper() or secrets.token_hex(5).upper())[:32]
    if not re.fullmatch(r"[A-Z0-9_-]+", code):
        raise HTTPException(400, "Код: латиница, цифры, - и _")
    exp = db.now() + body.days_valid * DAY if body.days_valid else None
    try:
        await db.run("INSERT INTO promos(code,kind,value,uses_left,expires_at,created_at) VALUES(?,?,?,?,?,?)",
                     code, body.kind, body.value, max(1, body.uses), exp, db.now())
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, "Такой код уже есть") from e
    return await promos(a)


@router.delete("/promos/{code}")
async def promo_delete(code: str, a: dict = Depends(admin)):
    await db.run("DELETE FROM promos WHERE code=?", code)
    return await promos(a)


# ---------- панели ----------
class PanelIn(BaseModel):
    kind: str
    name: str
    url: str = ""
    creds: dict = {}
    opts: dict = {}
    active: bool = True


def _panel_out(row: dict, readonly: bool) -> dict:
    creds = json.loads(row["creds"] or "{}")
    opts = json.loads(row["opts"] or "{}")
    opts.pop("caddy_key", None)
    if readonly:
        opts = {}
    return {**row, "creds": {k: ("••••••••" if v else "") for k, v in creds.items()},
            "opts": opts, "url": "https://•••" if readonly and row["url"] else row["url"],
            "features": sorted(panels.KINDS[row["kind"]].FEATURES), "title": panels.KINDS[row["kind"]].title}


@router.get("/panels")
async def panels_list(a: dict = Depends(admin)):
    rows = await db.all("SELECT * FROM panels ORDER BY id")
    return {"items": [_panel_out(r, a["readonly"]) for r in rows],
            "kinds": {k: v.title for k, v in panels.KINDS.items()},
            "users": {r["panel_id"]: r["c"] for r in await db.all(
                "SELECT panel_id, COUNT(*) c FROM subs WHERE expire_at>? GROUP BY panel_id", db.now())}}


def _merge_creds(old: dict, new: dict) -> dict:
    """Маска «abcd••••» с фронта означает «не менять»."""
    return {k: (old.get(k, "") if "•" in str(v) else v) for k, v in new.items()}


@router.post("/panels")
async def panel_add(body: PanelIn, a: dict = Depends(admin)):
    if body.kind not in panels.KINDS:
        raise HTTPException(400, "Неизвестный тип панели")
    await db.run("INSERT INTO panels(kind,name,url,creds,opts,active) VALUES(?,?,?,?,?,?)", body.kind, body.name[:40],
                 body.url.strip(), json.dumps(body.creds), json.dumps(body.opts), int(body.active))
    return await panels_list(a)


@router.put("/panels/{pid}")
async def panel_save(pid: int, body: PanelIn, a: dict = Depends(admin)):
    row = await db.one("SELECT * FROM panels WHERE id=?", pid)
    if not row:
        raise HTTPException(404)
    creds = _merge_creds(json.loads(row["creds"] or "{}"), body.creds)
    opts = {**{k: v for k, v in json.loads(row["opts"] or "{}").items() if k == "caddy_key"}, **body.opts}
    await db.run("UPDATE panels SET name=?, url=?, creds=?, opts=?, active=? WHERE id=?", body.name[:40],
                 body.url.strip(), json.dumps(creds), json.dumps(opts), int(body.active), pid)
    return await panels_list(a)


@router.delete("/panels/{pid}")
async def panel_delete(pid: int, a: dict = Depends(admin)):
    if await db.val("SELECT COUNT(*) FROM subs WHERE panel_id=?", pid):
        raise HTTPException(400, "На панели есть подписки — выключи её вместо удаления")
    await db.run("DELETE FROM panels WHERE id=?", pid)
    return await panels_list(a)


@router.post("/panels/{pid}/test")
async def panel_test(pid: int, a: dict = Depends(admin)):
    try:
        p = await panels.get(pid)
        return await p.test()
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "info": str(e)[:300]}


@router.get("/panels/{pid}/options")
async def panel_options(pid: int, a: dict = Depends(admin)):
    if a["readonly"]:
        raise HTTPException(403, "В демо панели не опрашиваются")
    try:
        return await (await panels.get(pid)).options()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, "Панель не ответила — проверь адрес и ключ кнопкой «Проверить»") from e


# ---------- кассы ----------
@router.get("/payments")
async def payments_list(status: str = "paid", a: dict = Depends(admin)):
    items = await db.all("SELECT p.*, u.username, u.first_name FROM payments p LEFT JOIN users u "
                         "ON u.id=p.user_id WHERE p.status=? ORDER BY p.id DESC LIMIT 100", status)
    if a["readonly"]:
        items = [{**p, "username": None, "first_name": mask_name(p["first_name"]), "user_id": mask_id(p["user_id"]),
                  "ext_id": None, "promo": None} for p in items]
    return {"items": items,
            "methods": payments.METHODS,
            "conf": {m: {"enabled": bool(v.get("enabled"))} for m, v in (await payments.conf()).items()}
            if a["readonly"] else payments.mask(await payments.conf())}


@router.put("/payments/conf")
async def payments_conf(body: dict, a: dict = Depends(admin)):
    cur = await payments.conf()
    out = {}
    for m in payments.METHODS:
        new = body.get(m, {})
        old = cur.get(m, {})
        out[m] = {"enabled": bool(new.get("enabled"))}
        for f in payments.METHODS[m]["fields"]:
            v = str(new.get(f, ""))
            out[m][f] = old.get(f, "") if "•" in v else v.strip()
    await db.kv_set("payments", out)
    return {"conf": payments.mask(out)}


# ---------- рассылки ----------
class BroadcastIn(BaseModel):
    text: str
    segment: str = "all"
    button: str = ""   # "Текст|webapp:plans" или "Текст|https://..."


SEGMENTS = {"all": "Все", "active": "С активной подпиской", "expired": "Подписка закончилась",
            "trial": "На пробнике", "never_paid": "Ни разу не платили", "no_sub": "Без подписки"}


@router.get("/broadcasts")
async def broadcasts(a: dict = Depends(admin)):
    return {"items": await db.all("SELECT * FROM broadcasts ORDER BY id DESC LIMIT 30"), "segments": SEGMENTS}


@router.post("/broadcasts")
async def broadcast_add(body: BroadcastIn, a: dict = Depends(admin)):
    if body.segment not in SEGMENTS or not body.text.strip():
        raise HTTPException(400, "Нужен текст и аудитория")
    await db.run("INSERT INTO broadcasts(text,segment,button,created_at) VALUES(?,?,?,?)", body.text[:4000],
                 body.segment, body.button[:200], db.now())
    return await broadcasts(a)


@router.post("/broadcasts/{bid}/cancel")
async def broadcast_cancel(bid: int, a: dict = Depends(admin)):
    await db.run("UPDATE broadcasts SET status='cancelled' WHERE id=? AND status IN ('queued','running')", bid)
    return await broadcasts(a)


# ---------- сайт ----------
class SiteIn(BaseModel):
    domain: str
    target: str = "local"     # local | remote
    host: str = ""
    port: int = 22
    user: str = "root"
    password: str = ""
    key: str = ""


@router.get("/site")
async def site_get(a: dict = Depends(admin)):
    s = await settings.get()
    if a["readonly"]:
        return {"domain": "", "server": "", "status": "", "log": "", "local_ip": ""}
    return {**s["site"], "local_ip": await site.local_ip()}


@router.post("/site/deploy")
async def site_deploy(body: SiteIn, a: dict = Depends(admin)):
    if not re.fullmatch(r"(?=.{4,253}$)([a-z0-9-]{1,63}\.)+[a-z]{2,63}", body.domain.lower().strip()):
        raise HTTPException(400, "Домен вида vpn.example.com")
    if body.target == "remote" and not body.host:
        raise HTTPException(400, "Укажи IP сервера")
    await site.start(body.model_dump())
    return {"ok": True}


# ---------- сообщество ----------
@router.get("/community")
async def community_get(a: dict = Depends(admin)):
    if not license.SERVER:
        raise HTTPException(404, "Сообщество — функция проекта, не отдельной установки")
    s = await settings.get()
    comm = {"chat_id": 0, "topics": s["community"].get("topics", {})} if a["readonly"] else s["community"]
    return {**comm, "topics_all": [{"key": k, "emoji": e, "name": n} for k, e, n, *_ in community.TOPICS]}


@router.post("/community/setup")
async def community_setup(a: dict = Depends(admin)):
    return {"text": await community.setup_topics()}


class CommunityIn(BaseModel):
    announce_releases: bool


@router.put("/community")
async def community_put(body: CommunityIn, a: dict = Depends(admin)):
    s = await settings.get()
    await settings.update({"community": {**s["community"], "announce_releases": body.announce_releases}})
    return await community_get(a)


class NewsIn(BaseModel):
    text: str


@router.post("/community/news")
async def community_news(body: NewsIn, a: dict = Depends(admin)):
    return {"text": await community.post_news(body.text)}


# ---------- система и обновления ----------
STARTED = db.now()


@router.get("/system")
async def system(force: int = 0, a: dict = Depends(admin)):
    info = await updates.latest(force=bool(force) and not a["readonly"])
    bdir = config.DATA_DIR / "backups"
    backups = sorted(bdir.glob("*.sqlite3"), reverse=True)[:10] if bdir.exists() else []
    dbsize = config.DB_PATH.stat().st_size if config.DB_PATH.exists() else 0
    return {**info, "updater": updates.available(), "status": updates.status(), "uptime": db.now() - STARTED,
            "db_size": dbsize, "users": await db.val("SELECT COUNT(*) FROM users"),
            "backups": [] if a["readonly"] else [{"name": b.name, "size": b.stat().st_size, "at": int(b.stat().st_mtime)}
                                                 for b in backups]}


@router.post("/system/update")
async def system_update(a: dict = Depends(admin)):
    res = updates.request(a["id"])
    if res != "ok":
        raise HTTPException(400, res)
    await db.log("admin", f"{a['id']}: обновление запущено")
    return {"ok": True}


@router.post("/system/backup")
async def system_backup(a: dict = Depends(admin)):
    import sqlite3
    bdir = config.DATA_DIR / "backups"
    bdir.mkdir(exist_ok=True)
    name = time.strftime("faqvpn-%Y%m%d-%H%M%S.sqlite3")
    src, dst = sqlite3.connect(config.DB_PATH), sqlite3.connect(bdir / name)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    for old in sorted(bdir.glob("*.sqlite3"), reverse=True)[30:]:
        old.unlink()
    return await system(0, a)


# ---------- лицензия этой установки ----------
@router.get("/license")
async def license_get(a: dict = Depends(admin)):
    st = await license.status()
    if a["readonly"]:
        st["key"] = ""
    return {**st, "clients": await license.active_clients(), "free_limit": license.FREE_LIMIT, "server": license.SERVER,
            "plans": license.public_plans(), "checked_at": await db.kv_get("license_checked_at", 0)}


class LicenseKeyIn(BaseModel):
    key: str


@router.put("/license")
async def license_set(body: LicenseKeyIn, a: dict = Depends(admin)):
    k = body.key.strip().upper()
    if k and not re.fullmatch(r"FAQ(-[0-9A-F]{5}){4}", k):
        raise HTTPException(400, "Ключ выглядит как FAQ-XXXXX-XXXXX-XXXXX-XXXXX")
    await db.kv_set("license_key", k)
    await db.kv_set("license_token", None)
    st = await license.check(force=True)
    if k and not st["valid"]:
        raise HTTPException(400, st.get("reason") or "Сервер лицензий не подтвердил ключ — попробуй позже")
    return await license_get(a)


# ---------- сервер лицензий: управление ----------
def _need_server():
    if not license.SERVER:
        raise HTTPException(404, "Это не сервер лицензий")


@router.get("/licenses")
async def licenses_list(q: str = "", a: dict = Depends(admin)):
    _need_server()
    if a["readonly"]:
        return {"items": [], "stats": {}}
    where, args = "1=1", []
    if q:
        where = "(key LIKE ? OR bot_username LIKE ? OR CAST(owner_id AS TEXT)=?)"
        args = [f"%{q.upper()}%", f"%{q.lstrip('@')}%", q]
    items = await db.all(f"SELECT * FROM licenses WHERE {where} ORDER BY created_at DESC LIMIT 200", *args)
    stats = {
        "active": await db.val("SELECT COUNT(*) FROM licenses WHERE status='active' AND (expires_at=0 OR expires_at>?)", db.now()),
        "lifetime": await db.val("SELECT COUNT(*) FROM licenses WHERE status='active' AND expires_at=0"),
        "revenue": await db.val("SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='paid' AND kind LIKE 'lic_%'"),
        "month_revenue": await db.val("SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='paid' AND kind LIKE 'lic_%' "
                                      "AND paid_at>?", db.now() - 30 * DAY),
    }
    return {"items": items, "stats": stats, "plans": license.public_plans()}


class LicenseIssueIn(BaseModel):
    owner_id: int
    plan: str
    note: str = ""


@router.post("/licenses")
async def licenses_issue(body: LicenseIssueIn, a: dict = Depends(admin)):
    _need_server()
    if body.plan not in license.PLANS:
        raise HTTPException(400, "Неизвестный тариф")
    lic = await license.issue(body.owner_id, body.plan, note=body.note or f"выдана админом {a['id']}")
    from .. import tg
    await tg.safe("sendMessage", chat_id=body.owner_id, parse_mode="HTML", text=license.install_text(lic),
                  link_preview_options={"is_disabled": True})
    return await licenses_list("", a)


class LicenseActionIn(BaseModel):
    action: str        # revoke | restore | unbind | extend
    days: int = 30


@router.post("/licenses/{key}")
async def licenses_action(key: str, body: LicenseActionIn, a: dict = Depends(admin)):
    _need_server()
    lic = await db.one("SELECT * FROM licenses WHERE key=?", key)
    if not lic:
        raise HTTPException(404, "Ключ не найден")
    if body.action == "revoke":
        await db.run("UPDATE licenses SET status='revoked' WHERE key=?", key)
    elif body.action == "restore":
        await db.run("UPDATE licenses SET status='active' WHERE key=?", key)
    elif body.action == "unbind":
        await db.run("UPDATE licenses SET bot_id=NULL, bot_username=NULL WHERE key=?", key)
    elif body.action == "extend" and lic["expires_at"]:
        await db.run("UPDATE licenses SET expires_at=? WHERE key=?", max(lic["expires_at"], db.now()) + body.days * DAY, key)
    else:
        raise HTTPException(400, "Неизвестное действие")
    await db.log("license", f"{a['id']}: {body.action} {key}", lic["owner_id"])
    return await licenses_list("", a)


# ---------- источники, ссылки с метками (UTM) ----------
@router.get("/sources")
async def sources(a: dict = Depends(admin)):
    bot = (await db.kv_get("bot_me", {})).get("username", "")
    rows = await db.all("SELECT COALESCE(u.source,'прямые') src, COUNT(*) users, "
        "SUM(CASE WHEN EXISTS(SELECT 1 FROM payments p WHERE p.user_id=u.id AND p.status='paid' AND p.method!='balance') THEN 1 ELSE 0 END) payers "
        "FROM users u GROUP BY src ORDER BY users DESC LIMIT 100")
    revenue = {r["src"]: r["s"] for r in await db.all("SELECT COALESCE(u.source,'прямые') src, COALESCE(SUM(p.amount),0) s "
        "FROM users u JOIN payments p ON p.user_id=u.id WHERE p.status='paid' AND p.method!='balance' GROUP BY src")}
    items = [{"source": r["src"], "users": r["users"], "payers": r["payers"], "revenue": revenue.get(r["src"], 0),
              "cr": round(r["payers"] / r["users"] * 100, 1) if r["users"] else 0} for r in rows]
    camps = await db.all("SELECT * FROM campaigns ORDER BY created_at DESC LIMIT 100")
    return {"items": items, "campaigns": camps, "bot": bot}


class CampaignIn(BaseModel):
    title: str = ""
    source: str
    medium: str = ""
    campaign: str = ""


@router.post("/sources")
async def campaign_add(body: CampaignIn, a: dict = Depends(admin)):
    src = re.sub(r"[^a-zA-Z0-9_-]", "", body.source)[:30]
    if not src:
        raise HTTPException(400, "Метка источника: латиница, цифры, - и _")
    code = src if not await db.one("SELECT 1 FROM campaigns WHERE code=?", src) else f"{src}-{secrets.token_hex(2)}"
    await db.run("INSERT INTO campaigns(code,title,source,medium,campaign,created_at) VALUES(?,?,?,?,?,?)",
                 code, body.title[:60], src, body.medium[:30], body.campaign[:60], db.now())
    return await sources(a)


@router.delete("/sources/{code}")
async def campaign_del(code: str, a: dict = Depends(admin)):
    await db.run("DELETE FROM campaigns WHERE code=?", code)
    return await sources(a)


@router.get("/integrations")
async def integrations_get(a: dict = Depends(admin)):
    s = await settings.get()
    return {"webhook_url": "" if a["readonly"] else s.get("webhook_url", ""),
            "events": ["user_joined", "payment"], "has": bool(s.get("webhook_url"))}


class WebhookIn(BaseModel):
    webhook_url: str = ""


@router.put("/integrations")
async def integrations_put(body: WebhookIn, a: dict = Depends(admin)):
    url = body.webhook_url.strip()
    if url and not url.startswith("https://"):
        raise HTTPException(400, "Адрес должен начинаться с https://")
    await settings.update({"webhook_url": url})
    return {"ok": True}


@router.post("/integrations/test")
async def integrations_test(a: dict = Depends(admin)):
    await core.fire("test", {"message": "FAQ VPN webhook works"})
    return {"ok": True}
