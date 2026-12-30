"""Публикация релиза в топик «Новости» сообщества: python -m app.announce [версия]
Берёт раздел из CHANGELOG.md. Один релиз публикуется один раз (отметка в БД)."""
import asyncio
import logging
import re
import sys
from pathlib import Path

from . import __version__, community, config, db

REPO = "https://github.com/Pykucyka/faqvpn"


def parse(text: str, version: str) -> tuple[str, dict[str, list[str]]]:
    m = re.search(rf"^## {re.escape(version)}\b.*?$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        raise ValueError(f"в CHANGELOG нет раздела {version}")
    body, title, sections, cur = m.group(1), "", {}, None
    for line in body.strip().splitlines():
        line = line.strip()
        if line.startswith("### "):
            cur = line[4:].strip()
            sections[cur] = []
        elif line.startswith("- ") and cur:
            sections[cur].append(re.sub(r"\*\*|`", "", line[2:]))
        elif line and not cur:
            title = (title + " " + line).strip()
    return title, sections


def _digest(text: str, since: str, version: str) -> str:
    """Один пост за все пропущенные версии: свежая — подробно, прошлые — кратко."""
    import html
    from . import updates
    notes = [n for n in updates.changelog_since(text, since) if updates.vtuple(n["version"]) <= updates.vtuple(version)]
    if not notes:
        return ""
    head = notes[0]
    msg = community.release_text(head["version"], head["title"], head["items"], REPO)
    if len(notes) > 1:
        older = []
        for n in notes[1:]:
            items = [i for its in n["items"].values() for i in its][:3]
            older.append(f"<b>{n['version']}</b> — {html.escape(n['title'])}" + "".join(f"\n— {html.escape(i)}" for i in items))
        tail = "\n\n<b>Также в прошлых версиях</b>\n" + "\n\n".join(older)
        cut = msg.find("\n<b>Как обновиться</b>")
        msg = msg[:cut] + tail + "\n" + msg[cut:] if cut > 0 else msg + tail
    return msg[:4000]


async def publish(version: str | None = None) -> str:
    """Опубликовать в «Новостях» всё новое с прошлой публикации. Повторно ничего не шлёт."""
    version = version or __version__
    if await db.kv_get(f"announced:{version}"):
        return "уже опубликовано"
    path = next((p for p in (config.BASE.parent / "CHANGELOG.md", config.BASE / "CHANGELOG.md") if p.exists()), None)
    if not path:
        return "CHANGELOG.md не найден"
    from . import updates
    done = [k.split(":", 1)[1] for k in [r["key"] for r in await db.all("SELECT key FROM kv WHERE key LIKE 'announced:%'")]]
    since = max(done, key=updates.vtuple) if done else ""
    text = path.read_text(encoding="utf-8")
    msg = _digest(text, since or "0.0.0", version) if since else ""
    if not msg:
        title, sections = parse(text, version)
        msg = community.release_text(version, title, sections, REPO)
    res = await community.post_news(msg)
    if res.startswith("Опубликовано"):
        await db.kv_set(f"announced:{version}", True)
    return res


async def auto() -> None:
    """При старте: если владелец включил «публиковать обновления» — пост о новой версии."""
    from . import settings
    comm = (await settings.get())["community"]
    if comm.get("announce_releases") and comm.get("chat_id") and (comm.get("topics") or {}).get("news"):
        res = await publish()
        if res != "уже опубликовано":
            logging.getLogger("announce").info("release post: %s", res)


async def main(version: str) -> None:
    await db.conn()
    print(await publish(version))
    await db.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else __version__))
