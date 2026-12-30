"""Remnawave: Bearer-токен API, сквады, HWID-устройства, статистика."""
from datetime import datetime, timezone

from .base import GB, Panel, PanelError, PanelUser, check


def _iso(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _ts(iso: str | None) -> int:
    if not iso:
        return 0
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())


class RemnawavePanel(Panel):
    kind = "remnawave"
    title = "Remnawave"
    FEATURES = {"devices", "squads", "online", "reset_traffic"}

    def http(self, **kw):
        headers = {"Authorization": f"Bearer {self.creds.get('token', '')}"}
        if self.opts.get("caddy_key"):  # защита панели заголовком через reverse proxy
            headers["X-Api-Key"] = self.opts["caddy_key"]
        return super().http(headers=headers, **kw)

    async def _req(self, method: str, path: str, **kw) -> dict:
        async with self.http() as c:
            data = check(await c.request(method, path, **kw), f"Remnawave {path}")
        return data.get("response", data)

    async def test(self) -> dict:
        squads = await self.options()
        return {"ok": True, "info": f"сквадов: {len(squads['squads'])}"}

    async def system_stats(self) -> dict | None:
        try:
            st = await self._req("GET", "/api/system/stats")
        except PanelError:
            return None
        users = st.get("users", st)
        nodes = st.get("nodes") or st.get("onlineStats") or {}
        online = users.get("onlineLastMinute") or users.get("online") or st.get("onlineUsers") or 0
        total = users.get("totalUsers") or users.get("total") or st.get("totalUsers") or 0
        traffic = st.get("totalTraffic") or (st.get("bandwidth") or {}).get("total") or users.get("totalTrafficBytes") or 0

        def _num(x):
            if isinstance(x, (int, float)):
                return int(x)
            if isinstance(x, str) and x.replace(".", "").isdigit():
                return int(float(x))
            return 0
        return {"online": _num(online), "total": _num(total), "traffic_bytes": _num(traffic),
                "nodes_online": _num(nodes.get("online", 0)) if isinstance(nodes, dict) else 0,
                "nodes_total": _num(nodes.get("total", 0)) if isinstance(nodes, dict) else 0}

    async def options(self) -> dict:
        data = await self._req("GET", "/api/internal-squads")
        items = data.get("internalSquads", data if isinstance(data, list) else [])
        return {"squads": [{"id": s["uuid"], "name": s["name"]} for s in items]}

    def _user(self, u: dict) -> PanelUser:
        traffic = u.get("userTraffic") or {}
        used = traffic.get("usedTrafficBytes", u.get("usedTrafficBytes", 0)) or 0
        online = traffic.get("onlineAt") or u.get("onlineAt")
        return PanelUser(uid=u["uuid"], sub_url=u.get("subscriptionUrl", ""), used_bytes=int(used),
                         limit_bytes=int(u.get("trafficLimitBytes") or 0), expire_at=_ts(u.get("expireAt")),
                         enabled=u.get("status") == "ACTIVE", online_at=_ts(online),
                         extra={"short": u.get("shortUuid", "")})

    async def create(self, tg_id, username, expire_at, traffic_gb, devices) -> PanelUser:
        body = {
            "username": f"{self.opts.get('prefix', 'px')}_{tg_id}",
            "expireAt": _iso(expire_at), "telegramId": tg_id,
            "trafficLimitBytes": traffic_gb * GB, "trafficLimitStrategy": self.opts.get("strategy", "MONTH"),
            "hwidDeviceLimit": devices, "description": username or "",
            "activeInternalSquads": self.opts.get("squads") or [],
        }
        try:
            return self._user(await self._req("POST", "/api/users", json=body))
        except PanelError as e:
            if "already exists" not in str(e) and "A019" not in str(e):
                raise
            u = await self._req("GET", f"/api/users/by-username/{body['username']}")
            await self.update(u["uuid"], expire_at=expire_at, traffic_gb=traffic_gb, devices=devices, enabled=True)
            return await self.get(u["uuid"])

    async def update(self, uid, *, expire_at=None, traffic_gb=None, devices=None, enabled=None):
        body: dict = {"uuid": uid}
        if expire_at is not None:
            body["expireAt"] = _iso(expire_at)
        if traffic_gb is not None:
            body["trafficLimitBytes"] = traffic_gb * GB
        if devices is not None:
            body["hwidDeviceLimit"] = devices
        if enabled is not None:
            body["status"] = "ACTIVE" if enabled else "DISABLED"
        await self._req("PATCH", "/api/users", json=body)

    async def get(self, uid) -> PanelUser:
        return self._user(await self._req("GET", f"/api/users/{uid}"))

    async def devices(self, uid) -> list[dict]:
        data = await self._req("GET", f"/api/hwid/devices/{uid}")
        return [{"hwid": d.get("hwid"), "name": " ".join(x for x in (d.get("deviceModel"), d.get("platform")) if x)
                 or "Устройство", "os": d.get("osVersion") or "", "added": _ts(d.get("createdAt"))}
                for d in data.get("devices", [])]

    async def delete_device(self, uid, hwid):
        await self._req("POST", "/api/hwid/devices/delete", json={"userUuid": uid, "hwid": hwid})

    async def reset_traffic(self, uid):
        await self._req("POST", f"/api/users/{uid}/actions/reset-traffic")
