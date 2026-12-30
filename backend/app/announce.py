"""Публикация релиза в топик «Новости» сообщества: python -m app.announce [версия]
Берёт раздел из CHANGELOG.md. Один релиз публикуется один раз (отметка в БД)."""
import asyncio
import re
import sys
from pathlib import Path

from . import __version__, community, config, db

REPO = "https://github.com/Pykucyka/proxima"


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


async def publish(version: str = __version__) -> str:
    """Опубликовать релиз в «Новостях», если ещё не публиковали. Работает и внутри запущенного бота."""
    if await db.kv_get(f"announced:{version}"):
        return "уже опубликовано"
    path = next((p for p in (config.BASE.parent / "CHANGELOG.md", config.BASE / "CHANGELOG.md") if p.exists()), None)
    if not path:
        return "CHANGELOG.md не найден"
    title, sections = parse(path.read_text(encoding="utf-8"), version)
    res = await community.post_news(community.release_text(version, title, sections, REPO))
    if res.startswith("Опубликовано"):
        await db.kv_set(f"announced:{version}", True)
    return res


async def main(version: str) -> None:
    await db.conn()
    print(await publish(version))
    await db.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else __version__))
