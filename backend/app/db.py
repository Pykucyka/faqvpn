"""SQLite (WAL) — одна связь на процесс. Тянет десятки тысяч клиентов без отдельного сервера БД."""
import json
import time

import aiosqlite

from . import config

_db: aiosqlite.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, lang TEXT,
  balance INTEGER NOT NULL DEFAULT 0, ref_by INTEGER, trial_used INTEGER NOT NULL DEFAULT 0,
  banned INTEGER NOT NULL DEFAULT 0, blocked_bot INTEGER NOT NULL DEFAULT 0,
  source TEXT, note TEXT, created_at INTEGER NOT NULL, last_seen INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS users_ref ON users(ref_by);
CREATE TABLE IF NOT EXISTS subs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, plan_id INTEGER, panel_id INTEGER,
  panel_uid TEXT, sub_url TEXT, expire_at INTEGER NOT NULL, traffic_gb INTEGER NOT NULL DEFAULT 0,
  devices INTEGER NOT NULL DEFAULT 0, is_trial INTEGER NOT NULL DEFAULT 0, notified TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS subs_user ON subs(user_id);
CREATE INDEX IF NOT EXISTS subs_exp ON subs(expire_at);
CREATE TABLE IF NOT EXISTS plans(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, days INTEGER NOT NULL, price INTEGER NOT NULL,
  traffic_gb INTEGER NOT NULL DEFAULT 0, devices INTEGER NOT NULL DEFAULT 3, badge TEXT NOT NULL DEFAULT '',
  sort INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS payments(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, amount INTEGER NOT NULL, method TEXT NOT NULL,
  kind TEXT NOT NULL, plan_id INTEGER, status TEXT NOT NULL DEFAULT 'pending', ext_id TEXT, promo TEXT,
  created_at INTEGER NOT NULL, paid_at INTEGER
);
CREATE INDEX IF NOT EXISTS pay_user ON payments(user_id);
CREATE INDEX IF NOT EXISTS pay_paid ON payments(status, paid_at);
CREATE TABLE IF NOT EXISTS promos(
  code TEXT PRIMARY KEY, kind TEXT NOT NULL, value INTEGER NOT NULL, uses_left INTEGER NOT NULL DEFAULT 1,
  used INTEGER NOT NULL DEFAULT 0, expires_at INTEGER, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS promo_uses(code TEXT NOT NULL, user_id INTEGER NOT NULL, at INTEGER NOT NULL,
  PRIMARY KEY(code, user_id));
CREATE TABLE IF NOT EXISTS screens(
  key TEXT PRIMARY KEY, title TEXT NOT NULL, text TEXT NOT NULL DEFAULT '', media_type TEXT NOT NULL DEFAULT '',
  media_path TEXT NOT NULL DEFAULT '', media_file_id TEXT NOT NULL DEFAULT '', buttons TEXT NOT NULL DEFAULT '[]',
  sort INTEGER NOT NULL DEFAULT 0, system INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS panels(
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, name TEXT NOT NULL, url TEXT NOT NULL DEFAULT '',
  creds TEXT NOT NULL DEFAULT '{}', opts TEXT NOT NULL DEFAULT '{}', active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS broadcasts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, media_path TEXT NOT NULL DEFAULT '', segment TEXT NOT NULL,
  button TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'queued', total INTEGER NOT NULL DEFAULT 0,
  sent INTEGER NOT NULL DEFAULT 0, failed INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS campaigns(
  code TEXT PRIMARY KEY, title TEXT, source TEXT, medium TEXT, campaign TEXT, created_at INTEGER NOT NULL,
  clicks INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS offers(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, percent INTEGER NOT NULL, source TEXT,
  created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL, used INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS offers_user ON offers(user_id, used);
CREATE TABLE IF NOT EXISTS licenses(
  key TEXT PRIMARY KEY, plan TEXT NOT NULL, owner_id INTEGER NOT NULL, bot_id INTEGER, bot_username TEXT,
  expires_at INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'active', created_at INTEGER NOT NULL,
  payment_id INTEGER, note TEXT, last_check INTEGER, version TEXT, domain TEXT, clients INTEGER
);
CREATE INDEX IF NOT EXISTS lic_owner ON licenses(owner_id);
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS log(id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL, kind TEXT NOT NULL,
  user_id INTEGER, text TEXT NOT NULL);
"""


def now() -> int:
    return int(time.time())


async def conn() -> aiosqlite.Connection:
    global _db
    if _db is None:
        _db = await aiosqlite.connect(config.DB_PATH)
        _db.row_factory = aiosqlite.Row
        await _db.execute("PRAGMA journal_mode=WAL")
        await _db.execute("PRAGMA foreign_keys=ON")
        await _db.executescript(SCHEMA)
        await _db.commit()
    return _db


async def close():
    global _db
    if _db is not None:
        await _db.close()
        _db = None


async def run(sql: str, *args) -> int:
    db = await conn()
    cur = await db.execute(sql, args)
    await db.commit()
    return cur.lastrowid


async def one(sql: str, *args) -> dict | None:
    db = await conn()
    async with db.execute(sql, args) as cur:
        row = await cur.fetchone()
    return dict(row) if row else None


async def all(sql: str, *args) -> list[dict]:  # noqa: A001
    db = await conn()
    async with db.execute(sql, args) as cur:
        return [dict(r) for r in await cur.fetchall()]


async def val(sql: str, *args):
    row = await one(sql, *args)
    return next(iter(row.values())) if row else None


async def kv_get(key: str, default=None):
    row = await one("SELECT value FROM kv WHERE key=?", key)
    return json.loads(row["value"]) if row else default


async def kv_set(key: str, value) -> None:
    await run("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
              key, json.dumps(value, ensure_ascii=False))


async def log(kind: str, text: str, user_id: int | None = None) -> None:
    await run("INSERT INTO log(at,kind,user_id,text) VALUES(?,?,?,?)", now(), kind, user_id, text)
