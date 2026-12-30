"""Адаптеры VPN-панелей. Бот работает с любой через общий интерфейс Panel."""
import json

from .. import db
from .base import Panel, PanelError, PanelUser
from .demo import DemoPanel
from .marzban import MarzbanPanel
from .remnawave import RemnawavePanel
from .xui import XuiPanel

KINDS = {"remnawave": RemnawavePanel, "3x-ui": XuiPanel, "marzban": MarzbanPanel, "demo": DemoPanel}

__all__ = ["Panel", "PanelError", "PanelUser", "KINDS", "build", "get", "default"]


def build(row: dict) -> Panel:
    cls = KINDS[row["kind"]]
    return cls(row["id"], row["url"], json.loads(row["creds"] or "{}"), json.loads(row["opts"] or "{}"))


async def get(panel_id: int) -> Panel:
    row = await db.one("SELECT * FROM panels WHERE id=?", panel_id)
    if not row:
        raise PanelError("панель не найдена")
    return build(row)


async def default() -> Panel:
    row = await db.one("SELECT * FROM panels WHERE active=1 ORDER BY (kind='demo'), id LIMIT 1")
    if not row:
        raise PanelError("нет подключённой панели")
    return build(row)
