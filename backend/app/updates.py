"""Обновления: какая версия последняя, что в ней нового, и запуск обновления на сервере.

Обновление делает сам сервер (CLI `faqvpn update`): приложение только кладёт файл-заявку
data/update.request, а системный юнит faqvpn-updater его видит. Прогресс — в data/update.json.
"""
import json
import logging
import os
import re
import time

import httpx

from . import __version__, config, db, tg

log = logging.getLogger("updates")
REPO = os.getenv("FAQVPN_REPO") or os.getenv("PROXIMA_REPO") or "Pykucyka/faqvpn"
REQUEST = config.DATA_DIR / "update.request"
STATUS = config.DATA_DIR / "update.json"
_cache: dict = {"at": 0, "data": None}


def available() -> bool:
    """Можно ли обновляться из бота (установлено через установщик — есть системный юнит)."""
    return "1" in (os.getenv("FAQVPN_UPDATER"), os.getenv("PROXIMA_UPDATER"))  # второе — установки до переименования


def vtuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,)


def changelog_since(text: str, current: str) -> list[dict]:
    """Разделы CHANGELOG новее текущей версии: [{version, title, items: {Раздел: [..]}}]."""
    out = []
    for m in re.finditer(r"^## (\d+\.\d+\.\d+)[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S):
        ver, body = m.group(1), m.group(2)
        if vtuple(ver) <= vtuple(current):
            continue
        title, sections, cur = "", {}, None
        for line in body.strip().splitlines():
            line = line.strip()
            if line.startswith("### "):
                cur = line[4:]
                sections[cur] = []
            elif line.startswith("- ") and cur:
                sections[cur].append(re.sub(r"\*\*|`", "", line[2:]))
            elif line and not cur:
                title = (title + " " + line).strip()
        out.append({"version": ver, "title": title, "items": sections})
    return out


async def latest(force: bool = False) -> dict:
    if not force and _cache["data"] and time.time() - _cache["at"] < 1800:
        return _cache["data"]
    data = {"current": __version__, "latest": __version__, "notes": [], "error": ""}
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=True, headers={"Accept": "application/vnd.github+json"}) as c:
            r = await c.get(f"https://api.github.com/repos/{REPO}/releases/latest")
            tag = r.json().get("tag_name", "") if r.status_code == 200 else ""
            ref = tag or "main"
            ch = await c.get(f"https://raw.githubusercontent.com/{REPO}/{ref}/CHANGELOG.md")
        if tag:
            data["latest"] = tag.lstrip("v")
        data["notes"] = changelog_since(ch.text if ch.status_code == 200 else "", __version__)
        if data["notes"] and vtuple(data["notes"][0]["version"]) > vtuple(data["latest"]):
            data["latest"] = data["notes"][0]["version"]
    except (httpx.HTTPError, ValueError) as e:
        data["error"] = "GitHub не ответил"
        log.info("update check: %s", e)
    data["has_update"] = vtuple(data["latest"]) > vtuple(__version__)
    _cache.update(at=time.time(), data=data)
    return data


def status() -> dict:
    try:
        return json.loads(STATUS.read_text())
    except (OSError, ValueError):
        return {}


def request(by: int) -> str:
    if not available():
        return "Обновление из бота работает, когда FAQ VPN установлена через установщик. На сервере: faqvpn update"
    st = status()
    if st.get("state") == "running" and time.time() - st.get("at", 0) < 900:
        return "Обновление уже идёт"
    REQUEST.write_text(json.dumps({"by": by, "at": int(time.time())}))
    STATUS.write_text(json.dumps({"state": "running", "version": "", "message": "Заявка принята, начинаю",
                                  "at": int(time.time()), "by": by}, ensure_ascii=False))
    return "ok"


def release_text(note: dict) -> str:
    import html
    icons = {"Новое": "✨", "Улучшено": "⚡️", "Исправлено": "🩹", "Важно": "⚠️"}
    lines = [f"<b>{note['version']}</b>" + (f" — {html.escape(note['title'])}" if note["title"] else "")]
    for name, items in note["items"].items():
        lines.append(f"{icons.get(name, '•')} <b>{html.escape(name)}</b>")
        lines += [f"— {html.escape(i)}" for i in items[:8]]
    return "\n".join(lines)


async def report_after_restart() -> None:
    """После перезапуска сообщаем админам, чем закончилось обновление (один раз).
    Сервис поднимается раньше, чем апдейтер запишет итог, поэтому ждём его до 3 минут."""
    import asyncio
    for _ in range(60):
        st = status()
        if st.get("state") != "running" or time.time() - st.get("at", 0) > 900:
            break
        await asyncio.sleep(3)
    if st.get("state") not in ("done", "error") or st.get("reported") is not False:
        return
    st["reported"] = True
    try:
        STATUS.write_text(json.dumps(st, ensure_ascii=False))
    except OSError:
        return
    ok = st["state"] == "done"
    text = (f"✅ FAQ VPN обновлена до <b>{__version__}</b>." if ok else f"❌ Обновление не удалось: {st.get('message', '')}\n"
            "На сервере: <code>faqvpn logs</code>")
    for a in config.ADMIN_IDS:
        await tg.safe("sendMessage", chat_id=a, text=text, parse_mode="HTML")


async def notify_new_version() -> None:
    """Раз в сутки: если вышла новая версия — одно сообщение админам с кнопкой."""
    data = await latest()
    if not data["has_update"] or await db.kv_get(f"update_notified:{data['latest']}"):
        return
    await db.kv_set(f"update_notified:{data['latest']}", True)
    text = "🚀 <b>Вышла новая версия FAQ VPN</b>\n\n" + "\n\n".join(release_text(n) for n in data["notes"][:3])
    kb = {"inline_keyboard": [[{"text": f"Обновить до {data['latest']}", "callback_data": "upd:go", "style": "primary"}]]} \
        if available() else None
    for a in config.ADMIN_IDS:
        await tg.safe("sendMessage", chat_id=a, text=text[:4000], parse_mode="HTML", reply_markup=kb)
