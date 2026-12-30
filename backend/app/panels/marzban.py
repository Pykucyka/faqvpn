"""Marzban (и совместимые форки): токен админа, пользователь = username."""
from .base import GB, Panel, PanelError, PanelUser, check


class MarzbanPanel(Panel):
    kind = "marzban"
    title = "Marzban"
    FEATURES = {"online", "reset_traffic"}

    async def _token(self, c) -> str:
        r = await c.post("/api/admin/token", data={"username": self.creds.get("username", ""),
                                                   "password": self.creds.get("password", "")})
        if r.status_code >= 400:
            raise PanelError("Marzban: неверный логин или пароль")
        return r.json()["access_token"]

    async def _req(self, method, path, **kw) -> dict:
        async with self.http() as c:
            c.headers["Authorization"] = f"Bearer {await self._token(c)}"
            return check(await c.request(method, path, **kw), f"Marzban {path}")

    async def test(self):
        data = await self._req("GET", "/api/system")
        return {"ok": True, "info": f"пользователей: {data.get('total_user', '?')}"}

    async def options(self):
        data = await self._req("GET", "/api/inbounds")
        return {"inbounds": [{"id": f"{proto}:{i['tag']}", "name": f"{proto} · {i['tag']}"}
                             for proto, items in data.items() for i in items]}

    def _user(self, u: dict) -> PanelUser:
        sub = u.get("subscription_url", "")
        if sub.startswith("/"):
            sub = self.opts.get("sub_base", self.url).rstrip("/") + sub
        return PanelUser(uid=u["username"], sub_url=sub, used_bytes=int(u.get("used_traffic") or 0),
                         limit_bytes=int(u.get("data_limit") or 0), expire_at=int(u.get("expire") or 0),
                         enabled=u.get("status") == "active")

    async def create(self, tg_id, username, expire_at, traffic_gb, devices):
        inbounds: dict[str, list[str]] = {}
        for item in self.opts.get("inbounds") or []:
            proto, tag = item.split(":", 1)
            inbounds.setdefault(proto, []).append(tag)
        protos = list(inbounds) or ["vless"]
        body = {"username": f"{self.opts.get('prefix', 'px')}_{tg_id}", "status": "active", "expire": expire_at,
                "data_limit": traffic_gb * GB, "data_limit_reset_strategy": "month",
                "proxies": {p: ({"flow": "xtls-rprx-vision"} if p == "vless" else {}) for p in protos},
                "inbounds": inbounds, "note": username or ""}
        return self._user(await self._req("POST", "/api/user", json=body))

    async def update(self, uid, *, expire_at=None, traffic_gb=None, devices=None, enabled=None):
        body: dict = {}
        if expire_at is not None:
            body["expire"] = expire_at
        if traffic_gb is not None:
            body["data_limit"] = traffic_gb * GB
        if enabled is not None:
            body["status"] = "active" if enabled else "disabled"
        if body:
            await self._req("PUT", f"/api/user/{uid}", json=body)

    async def get(self, uid):
        return self._user(await self._req("GET", f"/api/user/{uid}"))

    async def reset_traffic(self, uid):
        await self._req("POST", f"/api/user/{uid}/reset")
