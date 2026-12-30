import json

import pytest
from httpx import ASGITransport, AsyncClient

from app import bot, core, db, render, scheduler
from app.main import app

from .conftest import SENT, init_data


async def mk(uid=100, start=""):
    u, _ = await core.upsert_user({"id": uid, "first_name": "Юрич", "username": f"u{uid}"}, start)
    return u


async def test_trial_once():
    u = await mk()
    ok, _ = await core.activate_trial(u)
    assert ok
    st = await core.sub_state(u["id"])
    assert st["status"] == "active" and st["days_left"] == 3 and st["is_trial"]
    u = await db.one("SELECT * FROM users WHERE id=?", u["id"])
    ok, text = await core.activate_trial(u)
    assert not ok and "уже был" in text


async def test_referral_bonus_days_and_reward():
    await mk(1)
    friend = await mk(200, "ref_1")
    assert friend["ref_by"] == 1
    await core.activate_trial(friend)
    assert (await core.sub_state(200))["days_left"] == 6  # 3 + 3 бонус
    pid = await core.create_payment(200, 500, "demo", "plan", 2)
    assert await core.apply_paid(pid)
    assert not await core.apply_paid(pid)  # повторный вебхук — без двойного зачисления
    assert await db.val("SELECT balance FROM users WHERE id=1") == 100  # 20%
    st = await core.sub_state(200)
    assert st["days_left"] == 96 and not st["is_trial"]


async def test_self_ref_ignored():
    u = await mk(300, "ref_300")
    assert u["ref_by"] is None


async def test_promo_kinds():
    await mk()
    await db.run("INSERT INTO promos(code,kind,value,uses_left,created_at) VALUES('D7','days',7,5,0),"
                 "('B100','balance',100,1,0),('P50','percent',50,1,0)")
    ok, _ = await core.redeem_promo("d7", 100)
    assert ok and (await core.sub_state(100))["days_left"] == 7
    ok, _ = await core.redeem_promo("D7", 100)
    assert not ok  # одному клиенту — один раз
    await core.redeem_promo("B100", 100)
    assert await db.val("SELECT balance FROM users WHERE id=100") == 100
    plan = await db.one("SELECT * FROM plans WHERE id=1")
    price, promo = await core.price_for(plan, 100, "P50")
    assert price == 100 and promo["code"] == "P50"


async def test_balance_buy():
    await mk()
    await db.run("UPDATE users SET balance=150 WHERE id=100")
    ok, text = await core.buy_with_balance(100, 1)
    assert not ok and "Не хватает" in text
    await db.run("UPDATE users SET balance=250 WHERE id=100")
    ok, _ = await core.buy_with_balance(100, 1)
    assert ok and await db.val("SELECT balance FROM users WHERE id=100") == 51
    assert (await core.sub_state(100))["days_left"] == 30


async def test_render_visibility_and_vars():
    u = await mk()
    view = await render.build("main", u)
    texts = [b["text"] for row in view["markup"]["inline_keyboard"] for b in row]
    assert "Попробовать бесплатно" in texts and "Привет, Юрич!" in view["text"]
    assert view["markup"]["inline_keyboard"][1][0]["web_app"]["url"].startswith("https://px.test/?open=home")
    await core.activate_trial(await db.one("SELECT * FROM users WHERE id=100"))
    view = await render.build("main", await db.one("SELECT * FROM users WHERE id=100"))
    texts = [b["text"] for row in view["markup"]["inline_keyboard"] for b in row]
    assert "Попробовать бесплатно" not in texts and "Трафик" in view["text"]


async def test_start_and_navigation_edits_in_place():
    msg = {"chat": {"id": 100, "type": "private"}, "from": {"id": 100, "first_name": "Юрич"}, "text": "/start"}
    await bot.on_message(msg)
    assert any(m == "sendMessage" or m == "sendAnimation" for m, _ in SENT)
    SENT.clear()
    q = {"id": "q", "from": {"id": 100, "first_name": "Юрич"}, "data": "s:help",
         "message": {"message_id": 5, "chat": {"id": 100}, "text": "x"}}
    await bot.on_callback(q)
    assert [m for m, _ in SENT if m == "editMessageText"]


async def test_reminders_once():
    u = await mk()
    await core.grant(u["id"], 1)
    await db.run("UPDATE subs SET expire_at=? WHERE user_id=100", db.now() + 3600)
    await scheduler.reminders()
    await scheduler.reminders()
    assert len([1 for m, p in SENT if m == "sendMessage" and p["chat_id"] == 100]) == 1


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c


async def test_api_me_and_demo_checkout(client):
    r = await client.get("/api/app/me", headers={"X-Init-Data": init_data(100)})
    assert r.status_code == 200 and r.json()["user"]["trial_available"]
    assert r.json()["apps"][0]["id"] == "nya"
    # в DEMO_MODE тестовая касса включена по умолчанию
    r = await client.post("/api/app/checkout", headers={"X-Init-Data": init_data(100)},
                          json={"kind": "plan", "plan_id": 1, "method": "demo"})
    pid = r.json()["payment_id"]
    r = await client.post(f"/api/app/pay/{pid}/demo", headers={"X-Init-Data": init_data(100)})
    assert r.status_code == 200
    assert (await core.sub_state(100))["days_left"] == 30


async def test_api_rejects_bad_init_data(client):
    r = await client.get("/api/app/me", headers={"X-Init-Data": "user=%7B%22id%22%3A1%7D&hash=bad"})
    assert r.status_code == 401


async def test_admin_demo_readonly(client):
    r = await client.get("/api/admin/dashboard", headers={"X-Init-Data": init_data(555)})
    assert r.status_code == 200 and r.json()["readonly"]
    r = await client.put("/api/admin/settings", headers={"X-Init-Data": init_data(555)}, json={"brand": "x"})
    assert r.status_code == 403
    r = await client.put("/api/admin/settings", headers={"X-Init-Data": init_data(1)}, json={"brand": "Нова"})
    assert r.status_code == 200 and r.json()["brand"] == "Нова"


async def test_admin_screen_save_validates(client):
    h = {"X-Init-Data": init_data(1)}
    bad = {"title": "X", "text": "t", "buttons": [[{"text": "К", "action": "screen", "value": "nope"}]]}
    assert (await client.put("/api/admin/screens/promo", headers=h, json=bad)).status_code == 400
    good = {"title": "Акция", "text": "Скидка {name}", "buttons": [[{"text": "Назад", "action": "screen",
                                                                      "value": "main"}]]}
    assert (await client.put("/api/admin/screens/promo", headers=h, json=good)).status_code == 200
    rows = (await client.get("/api/admin/screens", headers=h)).json()["items"]
    assert any(r["key"] == "promo" for r in rows)


async def test_panel_secrets_masked(client):
    h = {"X-Init-Data": init_data(1)}
    await client.post("/api/admin/panels", headers=h, json={"kind": "remnawave", "name": "RW", "url": "https://p",
                                                           "creds": {"token": "secret-token-123"}})
    items = (await client.get("/api/admin/panels", headers=h)).json()["items"]
    rw = [i for i in items if i["kind"] == "remnawave"][0]
    assert "secret-token-123" not in json.dumps(rw)
    await client.put(f"/api/admin/panels/{rw['id']}", headers=h, json={**rw, "creds": rw["creds"]})
    row = await db.one("SELECT creds FROM panels WHERE id=?", rw["id"])
    assert json.loads(row["creds"])["token"] == "secret-token-123"


async def test_demo_guest_sees_masked_data_and_can_preview(client):
    await mk(4242)
    g = {"X-Init-Data": init_data(555)}
    items = (await client.get("/api/admin/users", headers=g)).json()["items"]
    assert items and all(i["id"] == 0 and i["username"] is None and "•••" in i["first_name"] for i in items)
    assert (await client.get("/api/admin/users/4242", headers=g)).status_code == 403
    assert (await client.get("/api/admin/users?q=4242", headers=g)).json()["items"] == []
    await mk(555)
    assert (await client.post("/api/admin/screens/main/preview", headers=g)).status_code == 200
    assert (await client.post("/api/admin/screens/main/media", headers=g)).status_code == 403


async def test_promo_parallel_claim_once():
    import asyncio
    await mk()
    await db.run("INSERT INTO promos(code,kind,value,uses_left,created_at) VALUES('ONE','balance',100,1,0)")
    res = await asyncio.gather(*[core.redeem_promo("ONE", 100) for _ in range(5)])
    assert sum(ok for ok, _ in res) == 1
    assert await db.val("SELECT balance FROM users WHERE id=100") == 100


async def test_trial_parallel_once():
    import asyncio
    u = await mk()
    res = await asyncio.gather(*[core.activate_trial(u) for _ in range(4)])
    assert sum(ok for ok, _ in res) == 1
    assert await db.val("SELECT COUNT(*) FROM subs WHERE user_id=100") == 1


async def test_percent_promo_reserved_and_released_on_failed_balance_buy():
    await mk()
    await db.run("INSERT INTO promos(code,kind,value,uses_left,created_at) VALUES('HALF','percent',50,1,0)")
    ok, _ = await core.buy_with_balance(100, 1, "HALF")   # баланса нет
    assert not ok and await db.val("SELECT uses_left FROM promos WHERE code='HALF'") == 1
    await db.run("UPDATE users SET balance=100 WHERE id=100")
    ok, _ = await core.buy_with_balance(100, 1, "HALF")
    assert ok and await db.val("SELECT uses_left FROM promos WHERE code='HALF'") == 0
    assert await db.val("SELECT balance FROM users WHERE id=100") == 0


async def test_expired_invoice_still_credited_when_paid_late():
    await mk()
    pid = await core.create_payment(100, 199, "yookassa", "plan", 1)
    await db.run("UPDATE payments SET created_at=? WHERE id=?", db.now() - 2 * 86400, pid)
    await scheduler.expire_payments()
    assert await db.val("SELECT status FROM payments WHERE id=?", pid) == "expired"
    assert await core.apply_paid(pid, "late")
    assert (await core.sub_state(100))["days_left"] == 30


CL = """# История
## 0.3.0 — x
Третий.
### Новое
- Фича **три**
## 0.2.0 — x
### Исправлено
- Баг
## 0.1.0 — x
### Новое
- Старт
"""


def test_changelog_since():
    from app import updates
    notes = updates.changelog_since(CL, "0.1.0")
    assert [n["version"] for n in notes] == ["0.3.0", "0.2.0"]
    assert notes[0]["items"]["Новое"] == ["Фича три"] and notes[0]["title"] == "Третий."


async def test_update_request_and_bot_button(monkeypatch, client):
    import json as _j
    from app import updates
    monkeypatch.setattr(updates, "available", lambda: True)
    async def fake_latest(force=False):
        return {"current": "0.1.0", "latest": "0.3.0", "notes": updates.changelog_since(CL, "0.1.0"), "error": "", "has_update": True}
    monkeypatch.setattr(updates, "latest", fake_latest)
    await bot.on_message({"chat": {"id": 1, "type": "private"}, "from": {"id": 1, "first_name": "A"}, "text": "/update"})
    sent = [p for m, p in SENT if m == "sendMessage" and p.get("reply_markup")]
    assert sent and sent[-1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "upd:go"
    await bot.on_callback({"id": "q", "from": {"id": 1, "first_name": "A"}, "data": "upd:go",
                           "message": {"message_id": 3, "chat": {"id": 1}}})
    assert updates.REQUEST.exists() and _j.loads(updates.STATUS.read_text())["state"] == "running"
    assert updates.request(1) == "Обновление уже идёт"
    r = await client.get("/api/admin/system", headers={"X-Init-Data": init_data(1)})
    assert r.json()["has_update"] and r.json()["status"]["state"] == "running"
    updates.REQUEST.unlink(); updates.STATUS.unlink()


async def test_non_admin_cannot_trigger_update(monkeypatch):
    from app import updates
    monkeypatch.setattr(updates, "available", lambda: True)
    await bot.on_callback({"id": "q", "from": {"id": 777, "first_name": "X"}, "data": "upd:go",
                           "message": {"message_id": 3, "chat": {"id": 777}}})
    assert not updates.REQUEST.exists()


async def test_report_after_restart_waits_for_result(monkeypatch):
    import asyncio, json as _j
    from app import updates
    updates.STATUS.write_text(_j.dumps({"state": "running", "at": int(__import__("time").time())}))
    real_sleep = asyncio.sleep
    async def fast_sleep(_):
        updates.STATUS.write_text(_j.dumps({"state": "done", "version": "9.9.9", "reported": False}))
        await real_sleep(0)
    monkeypatch.setattr(asyncio, "sleep", fast_sleep)
    await updates.report_after_restart()
    assert any(m == "sendMessage" and "обновлена" in p["text"] for m, p in SENT)
    assert _j.loads(updates.STATUS.read_text())["reported"] is True
    updates.STATUS.unlink()


def test_cli_is_complete():
    """CLI попадает в каждый релиз — проверяем, что он цел и в нём есть все команды."""
    import subprocess
    from pathlib import Path
    cli = Path(__file__).resolve().parents[2] / "cli" / "faqvpn"
    text = cli.read_text()
    assert subprocess.run(["bash", "-n", str(cli)]).returncode == 0
    for cmd in ("install)", "update)", "_finish)", "_migrate)", "status)", "doctor)", "backup)", "restore)", "uninstall)"):
        assert cmd in text, cmd
    assert len(text.splitlines()) > 300


async def test_release_digest_and_auto_announce(monkeypatch):
    from app import announce, settings as st
    text = CL.replace("# История", "# История")
    msg = announce._digest(text, "0.1.0", "0.3.0")
    assert "0.3.0" in msg and "Также в прошлых версиях" in msg and "0.2.0" in msg
    await db.kv_set("announced:0.1.0", True)
    s = await st.get()
    await st.update({"community": {**s["community"], "chat_id": -100, "topics": {"news": 5}, "announce_releases": True}})
    monkeypatch.setattr(announce, "__version__", "0.1.0")
    await announce.auto()  # 0.1.0 уже опубликован — ничего не шлём
    assert not [1 for m, p in SENT if m == "sendMessage" and p.get("message_thread_id") == 5]


@pytest.fixture
def lic_keys(monkeypatch, tmp_path):
    import base64
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from app import license
    k = Ed25519PrivateKey.generate()
    pem = tmp_path / "k.pem"
    pem.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    monkeypatch.setenv("LICENSE_PRIVATE_KEY_FILE", str(pem))
    monkeypatch.setattr(license, "PUBLIC_KEY", base64.b64encode(k.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode())
    return license


async def test_license_server_binds_and_signs(lic_keys):
    lic = await lic_keys.issue(42, "year")
    t = await lic_keys.answer({"key": lic["key"], "bot_id": 1001, "bot_username": "a_bot"})
    d = lic_keys.verify(t)
    assert d["valid"] and d["plan"] == "year" and d["bot_id"] == 1001
    t2 = lic_keys.verify(await lic_keys.answer({"key": lic["key"], "bot_id": 2002}))
    assert not t2["valid"] and "другому боту" in t2["reason"]
    t["data"]["plan"] = "lifetime"   # подмена ответа ломает подпись
    assert lic_keys.verify(t) is None
    again = await lic_keys.issue(42, "month")   # повторная покупка продлевает тот же ключ
    assert again["key"] == lic["key"] and again["expires_at"] > lic["expires_at"]


async def test_client_status_free_limit_and_grace(lic_keys, monkeypatch):
    lic = await lic_keys.issue(7, "month")
    await db.kv_set("license_key", lic["key"])
    await db.kv_set("bot_me", {"id": 9, "username": "pxbot"})
    await db.kv_set("license_token", await lic_keys.answer({"key": lic["key"], "bot_id": 9}))
    st = await lic_keys.status()
    assert st["valid"] and st["plan"] == "month"
    tok = await db.kv_get("license_token")
    tok["data"]["valid_until"] = db.now() - 1   # сервер давно не отвечал — грейс закончился
    await db.kv_set("license_token", tok)
    assert (await lic_keys.status())["plan"] == "free"
    monkeypatch.setattr(lic_keys, "FREE_LIMIT", 1)
    u = await mk(500)
    await core.grant(u["id"], 10)
    newbie = await mk(501)
    ok, text = await core.activate_trial(newbie)
    assert not ok and "не принимаем" in text
    await core.grant(500, 5)   # старый клиент продлевается без ограничений
    assert (await core.sub_state(500))["days_left"] == 15


async def test_license_checkout_rules(lic_keys, monkeypatch, client):
    h = {"X-Init-Data": init_data(300)}
    r = await client.post("/api/app/checkout", headers=h, json={"kind": "license", "license_plan": "year", "method": "demo"})
    assert r.status_code == 404   # не сервер лицензий
    monkeypatch.setattr(lic_keys, "SERVER", True)
    r = await client.post("/api/app/checkout", headers=h, json={"kind": "license", "license_plan": "year", "method": "demo"})
    assert r.status_code == 400   # тестовой кассой лицензию не купить
    pid = await core.create_payment(300, 11900, "stars", "lic_year")
    assert await core.apply_paid(pid, "ch_1")
    assert await db.val("SELECT plan FROM licenses WHERE owner_id=300") == "year"
    assert any("FAQ-" in p.get("text", "") for m, p in SENT if m == "sendMessage")


async def test_license_stars_forced_and_demo_plans_test_only(lic_keys, monkeypatch, client):
    monkeypatch.setattr(lic_keys, "SERVER", True)
    await db.kv_set("payments", {"stars": {"enabled": False}, "demo": {"enabled": True}})
    h = {"X-Init-Data": init_data(301)}
    r = await client.post("/api/app/checkout", headers=h, json={"kind": "license", "license_plan": "month", "method": "stars"})
    assert r.status_code == 200 and r.json()["invoice"]   # Stars для лицензий работают и без настройки кассы
    r = await client.post("/api/app/checkout", headers=h, json={"kind": "plan", "plan_id": 1, "method": "stars"})
    assert r.status_code == 400   # ненастоящий VPN в демо за настоящие деньги не продаём


async def test_internal_payment_kind_rejected(lic_keys, monkeypatch, client):
    monkeypatch.setattr(lic_keys, "SERVER", True)
    h = {"X-Init-Data": init_data(302)}
    r = await client.post("/api/app/checkout", headers=h, json={"kind": "lic_lifetime", "amount": 100, "method": "demo"})
    assert r.status_code == 422   # внутренние типы платежей снаружи не принимаются
    pid = await core.create_payment(302, 100, "demo", "lic_lifetime")   # даже если такая запись появится
    assert not await core.apply_paid(pid, "x")
    assert not await db.val("SELECT COUNT(*) FROM licenses WHERE owner_id=302")


async def test_license_requires_bot_id(lic_keys):
    lic = await lic_keys.issue(43, "month")
    d = lic_keys.verify(await lic_keys.answer({"key": lic["key"], "bot_id": 0}))
    assert not d["valid"]


async def test_winback_funnel_issues_discount(monkeypatch):
    from app import scheduler, settings as st
    u = await mk(600)
    await core.grant(u["id"], 1)
    # подписка истекла 25 часов назад
    await db.run("UPDATE subs SET expire_at=?, notified='' WHERE user_id=600", db.now() - 25 * 3600)
    s = await st.get()
    await st.update({"winback": s["winback"]})   # дефолтная воронка
    for _ in range(3):
        await scheduler.winback()   # по шагу за проход — доходим до шага со скидкой
    offer = await core.active_offer(600)
    assert offer and offer["percent"] == 20
    plan = await db.one("SELECT * FROM plans WHERE id=1")
    price, promo = await core.price_for(plan, 600)   # скидка применяется сама, без кода
    assert promo["value"] == 20 and price < plan["price"]
    # оплата с балансa списывает со скидкой и гасит купон
    await db.run("UPDATE users SET balance=100000 WHERE id=600")
    ok, _ = await core.buy_with_balance(600, 1)
    assert ok and await core.active_offer(600) is None


async def test_hourly_reminder_once(monkeypatch):
    from app import scheduler
    u = await mk(601)
    await core.grant(u["id"], 1)
    await db.run("UPDATE subs SET expire_at=?, notified='' WHERE user_id=601", db.now() + 2 * 3600)  # 2 ч до конца
    SENT.clear()
    await scheduler.reminders()
    await scheduler.reminders()
    assert len([1 for m, p in SENT if m == "sendMessage" and p["chat_id"] == 601]) == 1


async def test_campaign_source_tracking_and_conversion(client):
    h = {"X-Init-Data": init_data(1)}
    r = await client.post("/api/admin/sources", headers=h, json={"source": "tg_ads", "title": "Реклама"})
    assert r.status_code == 200 and any(c["code"] == "tg_ads" for c in r.json()["campaigns"])
    # клиент пришёл по метке
    await core.upsert_user({"id": 800, "first_name": "A"}, "c_tg_ads")
    assert await db.val("SELECT source FROM users WHERE id=800") == "tg_ads"
    assert await db.val("SELECT clicks FROM campaigns WHERE code='tg_ads'") == 1
    pid = await core.create_payment(800, 199, "stars", "plan", 1)
    await core.apply_paid(pid, "x")
    data = (await client.get("/api/admin/sources", headers=h)).json()
    row = [x for x in data["items"] if x["source"] == "tg_ads"][0]
    assert row["users"] == 1 and row["payers"] == 1 and row["revenue"] == 199


async def test_outgoing_webhook_fires(monkeypatch):
    import app.core as core_mod
    calls = []
    class FakeClient:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, json): calls.append((url, json))
    import httpx
    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    from app import settings as _st
    await _st.update({"webhook_url": "https://hook.example.com/x"})
    await core.fire("payment", {"user_id": 9, "amount": 100})
    import asyncio
    await asyncio.sleep(0.05)
    assert calls and calls[0][1]["event"] == "payment" and calls[0][1]["amount"] == 100


async def test_control_requires_owner_token(lic_keys, monkeypatch, client):
    import app.config as cfg
    monkeypatch.setattr(lic_keys, "SERVER", True)
    monkeypatch.setattr(cfg, "CONTROL_OWNER_ID", 6438083786)
    # обычный пользователь (id 1) не владелец пульта
    r = await client.get("/api/control/overview", headers={"X-Init-Data": init_data(1)})
    assert r.status_code == 403
    r = await client.get("/api/control/overview", headers={"X-Init-Data": init_data(6438083786)})
    assert r.status_code == 200 and "licenses_active" in r.json()


async def test_free_key_and_gated_download(lic_keys, monkeypatch, client, tmp_path):
    monkeypatch.setattr(lic_keys, "SERVER", True)
    monkeypatch.setattr(lic_keys, "DIST_DIR", str(tmp_path))
    (tmp_path / "faqvpn-latest.tar.gz").write_bytes(b"BUNDLE")
    # бесплатный ключ выдаётся и один на владельца
    r = await client.post("/api/license/free", headers={"X-Init-Data": init_data(900)})
    key = r.json()["key"]
    assert r.status_code == 200 and key.startswith("FAQ-")
    r2 = await client.post("/api/license/free", headers={"X-Init-Data": init_data(900)})
    assert r2.json()["key"] == key   # тот же
    # бесплатный ключ несёт лимит 50 и не «безлимит»
    tok = lic_keys.verify(await lic_keys.answer({"key": key, "bot_id": 55}))
    assert tok["valid"] and tok["plan"] == "free" and tok["limit"] == 50
    # скачать сборку можно по валидному ключу, по мусорному — нет
    assert (await client.get("/api/dist/faqvpn-latest.tar.gz", headers={"X-License-Key": key})).status_code == 200
    assert (await client.get("/api/dist/faqvpn-latest.tar.gz", headers={"X-License-Key": "FAQ-00000-00000-00000-00000"})).status_code == 403
    assert (await client.get("/api/dist/faqvpn-latest.tar.gz")).status_code == 403
    # обход пути запрещён
    assert (await client.get("/api/dist/..%2f..%2fetc%2fpasswd", headers={"X-License-Key": key})).status_code in (400, 404)


async def test_free_key_limit_enforced_pro_unlimited(lic_keys, monkeypatch):
    monkeypatch.setattr(lic_keys, "FREE_LIMIT", 1)
    await db.kv_set("bot_me", {"id": 77})
    free = await lic_keys.issue_free(10)
    await db.kv_set("license_key", free["key"])
    await db.kv_set("license_token", await lic_keys.answer({"key": free["key"], "bot_id": 77}))
    st = await lic_keys.status()
    assert st["plan"] == "free" and st["limit"] == 1 and not st["valid"]
    assert await lic_keys.can_accept_new_client()   # 0 клиентов < 1
    await mk(950); await core.grant(950, 5)
    assert not await lic_keys.can_accept_new_client()   # достигнут лимит 1


async def test_cache_fallback_without_redis(monkeypatch):
    from app import cache, config as cfg
    monkeypatch.setattr(cfg, "REDIS_URL", "")
    assert not await cache.ping()
    # rate limit в памяти: 3 попадания при лимите 2
    monkeypatch.setattr(cache, "_mem", {})
    assert not await cache.hit("k", 60, 2)
    assert not await cache.hit("k", 60, 2)
    assert await cache.hit("k", 60, 2)
    await cache.set("x", "v", 60)
    assert await cache.get("x") == "v"
