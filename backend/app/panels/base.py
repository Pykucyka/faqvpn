from dataclasses import dataclass, field

import httpx

GB = 1024 ** 3


class PanelError(Exception):
    pass


@dataclass
class PanelUser:
    uid: str                       # идентификатор в панели (uuid / email / username)
    sub_url: str = ""
    used_bytes: int = 0
    limit_bytes: int = 0           # 0 — безлимит
    expire_at: int = 0
    enabled: bool = True
    online_at: int = 0
    extra: dict = field(default_factory=dict)


class Panel:
    """Общий интерфейс. Чего панель не умеет — честно говорит через FEATURES."""
    kind = "base"
    title = "Панель"
    FEATURES: set[str] = set()     # devices, squads, online, reset_traffic

    def __init__(self, pid: int, url: str, creds: dict, opts: dict):
        self.id, self.url, self.creds, self.opts = pid, url.rstrip("/"), creds, opts

    def http(self, **kw) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.url, timeout=15, verify=not self.opts.get("insecure"), **kw)

    async def test(self) -> dict:
        raise NotImplementedError

    async def system_stats(self) -> dict | None:
        """Сводка панели для дашборда: {online, total, traffic_bytes, nodes_online, nodes_total}. None — нет данных."""
        return None

    async def options(self) -> dict:
        """Что можно выбрать в админке: сквады / инбаунды."""
        return {}

    async def create(self, tg_id: int, username: str, expire_at: int, traffic_gb: int, devices: int) -> PanelUser:
        raise NotImplementedError

    async def update(self, uid: str, *, expire_at: int | None = None, traffic_gb: int | None = None,
                     devices: int | None = None, enabled: bool | None = None) -> None:
        raise NotImplementedError

    async def get(self, uid: str) -> PanelUser:
        raise NotImplementedError

    async def devices(self, uid: str) -> list[dict]:
        return []

    async def delete_device(self, uid: str, hwid: str) -> None:
        raise PanelError("панель не поддерживает устройства")

    async def reset_traffic(self, uid: str) -> None:
        raise PanelError("панель не поддерживает сброс трафика")


def check(r: httpx.Response, what: str) -> dict:
    if r.status_code >= 400:
        raise PanelError(f"{what}: HTTP {r.status_code} {r.text[:200]}")
    try:
        return r.json()
    except ValueError as e:
        raise PanelError(f"{what}: не JSON") from e
