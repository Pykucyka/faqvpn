"""3x-ui: вход по логину/паролю (cookie), клиенты внутри инбаунда. Устройств и сквадов нет."""
import json
import uuid as uuidlib

from .base import GB, Panel, PanelError, PanelUser, check


class XuiPanel(Panel):
    kind = "3x-ui"
    title = "3x-ui"
    FEATURES = {"reset_traffic"}

    async def _client(self):
        c = self.http()
        r = await c.post("/login", data={"username": self.creds.get("username", ""),
                                         "password": self.creds.get("password", "")})
        if r.status_code >= 400 or not r.json().get("success"):
            await c.aclose()
            raise PanelError("3x-ui: неверный логин или пароль")
        return c

    async def _call(self, method: str, path: str, **kw) -> dict:
        c = await self._client()
        try:
            data = check(await c.request(method, path, **kw), f"3x-ui {path}")
        finally:
            await c.aclose()
        if not data.get("success", True):
            raise PanelError(f"3x-ui: {data.get('msg')}")
        return data

    async def test(self):
        opts = await self.options()
        return {"ok": True, "info": f"инбаундов: {len(opts['inbounds'])}"}

    async def options(self):
        data = await self._call("GET", "/panel/api/inbounds/list")
        return {"inbounds": [{"id": i["id"], "name": f"{i.get('remark') or i['protocol']} :{i['port']}"}
                             for i in data.get("obj") or []]}

    def _sub(self, sub_id: str) -> str:
        base = self.opts.get("sub_base", "").rstrip("/")
        return f"{base}/{sub_id}" if base else ""

    async def create(self, tg_id, username, expire_at, traffic_gb, devices):
        email = f"{self.opts.get('prefix', 'px')}_{tg_id}"
        sub_id = uuidlib.uuid4().hex[:16]
        client = {"id": str(uuidlib.uuid4()), "email": email, "limitIp": devices, "totalGB": traffic_gb * GB,
                  "expiryTime": expire_at * 1000, "enable": True, "tgId": str(tg_id), "subId": sub_id,
                  "flow": self.opts.get("flow", "xtls-rprx-vision")}
        inbound = int(self.opts.get("inbound_id") or 1)
        await self._call("POST", "/panel/api/inbounds/addClient",
                         json={"id": inbound, "settings": json.dumps({"clients": [client]})})
        return PanelUser(uid=email, sub_url=self._sub(sub_id), limit_bytes=traffic_gb * GB, expire_at=expire_at,
                         extra={"client_id": client["id"], "sub_id": sub_id, "inbound": inbound})

    async def _find(self, email: str) -> tuple[int, dict]:
        data = await self._call("GET", "/panel/api/inbounds/list")
        for ib in data.get("obj") or []:
            for cl in json.loads(ib.get("settings") or "{}").get("clients", []):
                if cl.get("email") == email:
                    return ib["id"], cl
        raise PanelError("3x-ui: клиент не найден")

    async def update(self, uid, *, expire_at=None, traffic_gb=None, devices=None, enabled=None):
        inbound, cl = await self._find(uid)
        if expire_at is not None:
            cl["expiryTime"] = expire_at * 1000
        if traffic_gb is not None:
            cl["totalGB"] = traffic_gb * GB
        if devices is not None:
            cl["limitIp"] = devices
        if enabled is not None:
            cl["enable"] = enabled
        await self._call("POST", f"/panel/api/inbounds/updateClient/{cl['id']}",
                         json={"id": inbound, "settings": json.dumps({"clients": [cl]})})

    async def get(self, uid):
        _, cl = await self._find(uid)
        t = (await self._call("GET", f"/panel/api/inbounds/getClientTraffics/{uid}")).get("obj") or {}
        return PanelUser(uid=uid, sub_url=self._sub(cl.get("subId", "")),
                         used_bytes=int(t.get("up", 0)) + int(t.get("down", 0)),
                         limit_bytes=int(cl.get("totalGB") or 0), expire_at=int(cl.get("expiryTime") or 0) // 1000,
                         enabled=bool(cl.get("enable", True)))

    async def reset_traffic(self, uid):
        inbound, _ = await self._find(uid)
        await self._call("POST", f"/panel/api/inbounds/{inbound}/resetClientTraffic/{uid}")
