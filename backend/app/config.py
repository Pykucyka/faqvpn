"""Настройки из окружения (.env). Всё, что меняется в админке, лежит в БД, а не здесь."""
import os
from pathlib import Path

from dotenv import load_dotenv

try:
    load_dotenv()  # локальный запуск; на сервере настройки передаёт systemd/Docker, а сам .env читает только root
except OSError:
    pass

BASE = Path(__file__).resolve().parent.parent
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x}
# Публичный адрес Mini App (https). Пусто — бот работает через long polling, Mini App недоступен.
PUBLIC_URL = os.getenv("PUBLIC_URL", "").rstrip("/")
DATA_DIR = Path(os.getenv("DATA_DIR", BASE / "data"))
DB_PATH = DATA_DIR / "faqvpn.sqlite3"
MEDIA_DIR = DATA_DIR / "media"
WEBAPP_DIST = Path(os.getenv("WEBAPP_DIST", BASE.parent / "webapp" / "dist"))
# Демо-режим: любой может открыть админку только на просмотр, секреты скрыты, оплата тестовая.
DEMO_MODE = os.getenv("DEMO_MODE", "0") == "1"
SECRET = os.getenv("SECRET", "")  # для подписи вебхуков и ключа шифрования
CONTROL_BOT_TOKEN = os.getenv("CONTROL_BOT_TOKEN", "")   # отдельный бот-пульт владельца проекта
CONTROL_OWNER_ID = int(os.getenv("CONTROL_OWNER_ID", "6438083786"))
REDIS_URL = os.getenv("REDIS_URL", "")  # опционально: redis://redis:6379/0
TZ = os.getenv("TZ_NAME", "Europe/Moscow")

DATA_DIR.mkdir(parents=True, exist_ok=True)
# База установок до переименования (Proxima) — переносим под новое имя один раз
_old = DATA_DIR / "proxima.sqlite3"
if _old.exists() and not DB_PATH.exists():
    for suffix in ("", "-wal", "-shm"):
        src = DATA_DIR / f"proxima.sqlite3{suffix}"
        if src.exists():
            src.replace(DATA_DIR / f"faqvpn.sqlite3{suffix}")
MEDIA_DIR.mkdir(parents=True, exist_ok=True)
