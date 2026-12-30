import hashlib
import hmac
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlencode

TMP = tempfile.mkdtemp()
os.environ.update(DATA_DIR=TMP, BOT_TOKEN="123:TEST", ADMIN_IDS="1", PUBLIC_URL="https://px.test", DEMO_MODE="1",
                  WEBAPP_DIST="/nonexistent")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from app import db, settings, tg  # noqa: E402

SENT: list = []


async def fake_call(method, **params):
    SENT.append((method, params))
    if method == "getMe":
        return {"id": 9, "username": "pxbot", "first_name": "Px"}
    if method == "createInvoiceLink":
        return "https://t.me/$inv"
    if method.startswith("send"):
        return {"message_id": len(SENT)}
    return True


async def fake_file(method, field, path, **params):
    SENT.append((method, params))
    return {"message_id": len(SENT), "animation": {"file_id": "FID"}}


@pytest.fixture(autouse=True)
async def env(monkeypatch):
    monkeypatch.setattr(tg, "call", fake_call)
    monkeypatch.setattr(tg, "call_file", fake_file)
    SENT.clear()
    await db.close()
    (Path(TMP) / "proxima.sqlite3").unlink(missing_ok=True)
    await db.conn()
    await settings.seed()
    await db.kv_set("bot_me", {"username": "pxbot"})
    yield
    await db.close()


def init_data(uid: int, name: str = "Тест") -> str:
    pairs = {"auth_date": str(int(time.time())), "user": json.dumps({"id": uid, "first_name": name})}
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", b"123:TEST", hashlib.sha256).digest()
    pairs["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(pairs)
