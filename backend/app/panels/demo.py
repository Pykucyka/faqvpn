"""Демо-панель: без реальных серверов, чтобы потрогать бота и кабинет. Данные — в kv."""
import hashlib
import random

from .. import db
from .base import GB, Panel, PanelUser


class DemoPanel(Panel):
    kind = "demo"
    title = "Демо"
    FEATURES = {"devices", "online"}

    async def test(self):
        return {"ok": True, "info": "демо-режим, ключи не настоящие"}

    async def system_stats(self):
        import random
        from .. import db
        active = await db.val("SELECT COUNT(DISTINCT user_id) FROM subs WHERE expire_at>?", db.now()) or 0
        return {"online": max(0, int(active * 0.4) + random.randint(0, 3)), "total": active,
                "traffic_bytes": active * random.randint(3, 20) * GB, "nodes_online": 3, "nodes_total": 3}

    async def create(self, tg_id, username, expire_at, traffic_gb, devices):
        uid = hashlib.sha256(f"demo{tg_id}".encode()).hexdigest()[:16]
        await db.kv_set(f"demo:{uid}", {"exp": expire_at, "gb": traffic_gb, "dev": devices, "on": True,
                                        "used": random.randint(1, 9) * GB // 3})
        return await self.get(uid)

    async def update(self, uid, *, expire_at=None, traffic_gb=None, devices=None, enabled=None):
        d = await db.kv_get(f"demo:{uid}", {})
        for k, v in (("exp", expire_at), ("gb", traffic_gb), ("dev", devices), ("on", enabled)):
            if v is not None:
                d[k] = v
        await db.kv_set(f"demo:{uid}", d)

    async def get(self, uid):
        d = await db.kv_get(f"demo:{uid}", {})
        return PanelUser(uid=uid, sub_url=f"https://demo.invalid/sub/{uid}", used_bytes=d.get("used", 0),
                         limit_bytes=d.get("gb", 0) * GB, expire_at=d.get("exp", 0), enabled=d.get("on", True),
                         online_at=db.now() - 120)

    async def devices(self, uid):
        return [{"hwid": "demo-iphone", "name": "iPhone 16 Pro · iOS", "os": "26.1", "added": db.now() - 86400 * 3},
                {"hwid": "demo-mac", "name": "MacBook Air · macOS", "os": "26.0", "added": db.now() - 86400}]

    async def delete_device(self, uid, hwid):
        return None
