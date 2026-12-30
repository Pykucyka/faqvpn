"""Локальные скриншоты Mini App: тестовая база, поддельный Telegram только для локального прогона.
Запуск: /root/netofnets/backend/.venv/bin/python tools/shots.py [out_dir]"""
import hashlib, hmac, json, os, random, sqlite3, subprocess, sys, tempfile, time
from pathlib import Path
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/px-shots")
OUT.mkdir(parents=True, exist_ok=True)
TOKEN, UID, PORT = "123:LOCAL", 777, 8131
data = tempfile.mkdtemp()
env = {**os.environ, "BOT_TOKEN": TOKEN, "ADMIN_IDS": str(UID), "DATA_DIR": data, "PUBLIC_URL": f"http://127.0.0.1:{PORT}",
       "WEBAPP_DIST": str(ROOT / "webapp/dist"), "DEMO_MODE": "1", "LICENSE_SERVER": "1", "CONTROL_BOT_TOKEN": TOKEN, "CONTROL_OWNER_ID": str(UID)}
srv = subprocess.Popen([str(ROOT / "backend/.venv/bin/uvicorn"), "app.main:app", "--port", str(PORT), "--log-level", "warning"],
                       cwd=ROOT / "backend", env=env)


def init_data(uid, name):
    pairs = {"auth_date": str(int(time.time())), "user": json.dumps({"id": uid, "first_name": name}, ensure_ascii=False)}
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(pairs)


def seed():
    import httpx
    h = {"X-Init-Data": init_data(UID, "Юрич")}
    for _ in range(40):
        try:
            httpx.get(f"http://127.0.0.1:{PORT}/health"); break
        except Exception:
            time.sleep(0.25)
    httpx.get(f"http://127.0.0.1:{PORT}/api/app/me", headers=h)
    r = httpx.post(f"http://127.0.0.1:{PORT}/api/app/checkout", headers=h, json={"kind": "plan", "plan_id": 2, "method": "demo"})
    httpx.post(f"http://127.0.0.1:{PORT}/api/app/pay/{r.json()['payment_id']}/demo", headers=h)
    db = sqlite3.connect(Path(data) / "faqvpn.sqlite3")
    now = int(time.time())
    names = ["Аня", "Макс", "Олег", "Катя", "Дима", "Лиза", "Игорь", "Соня", "Артём", "Вера"]
    for i in range(180):
        uid = 1000 + i
        t = now - random.randint(0, 29) * 86400
        db.execute("INSERT INTO users(id,username,first_name,created_at,last_seen,trial_used) VALUES(?,?,?,?,?,1)",
                   (uid, f"user{uid}", random.choice(names), t, t))
        if random.random() < .6:
            db.execute("INSERT INTO subs(user_id,panel_id,panel_uid,expire_at,traffic_gb,devices,is_trial,created_at) VALUES(?,1,'x',?,0,3,?,?)",
                       (uid, now + random.randint(-5, 60) * 86400, int(random.random() < .3), t))
        if random.random() < .35:
            amt = random.choice([199, 499, 899, 1590])
            db.execute("INSERT INTO payments(user_id,amount,method,kind,plan_id,status,created_at,paid_at) VALUES(?,?,?,?,1,'paid',?,?)",
                       (uid, amt, random.choice(["stars", "yookassa", "cryptobot"]), "plan", t, t + 600))
    db.execute("INSERT INTO log(at,kind,user_id,text) VALUES(?,?,?,?)", (now - 300, "pay", 1004, "499₽ yookassa plan"))
    for i, (plan, exp, bot, dom, ver, cl, lc) in enumerate([
        ("lifetime", 0, "clientvpn_bot", "vpn.example.com", "0.7.0", 214, now-600),
        ("year", now+300*86400, "swiftvpn_bot", "s.example.net", "0.7.0", 88, now-3600),
        ("month", now+12*86400, "nordbot", "n.example.io", "0.6.1", 12, now-9*86400),
        ("year", now-3*86400, "oldbot", "old.example.com", "0.5.0", 0, now-20*86400)]):
        db.execute("INSERT INTO licenses(key,plan,owner_id,bot_id,bot_username,domain,version,clients,expires_at,status,created_at,last_check,payment_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (f"FAQ-{i:05d}-AAAAA-BBBBB-CCCCC", plan, 2000+i, 7000+i, bot, dom, ver, cl, exp, "active", now-i*86400*10, lc, None))
        db.execute("INSERT INTO payments(user_id,amount,method,kind,status,created_at,paid_at) VALUES(?,?,?,?,?,?,?)",
                   (2000+i, {"lifetime":19900,"year":7900,"month":990}[plan], "stars", "lic_"+plan, "paid", now-i*86400*10, now-i*86400*10))
    db.execute("INSERT INTO offers(user_id,percent,source,created_at,expires_at,used) VALUES(?,?,?,?,?,0)", (UID, 35, "wb2", now, now + 172800))
    db.execute("INSERT INTO log(at,kind,user_id,text) VALUES(?,?,?,?)", (now - 120, "join", 1179, "новый клиент по рефке 1004"))
    db.commit()


STUB = """window.Telegram={WebApp:{initData:%s,initDataUnsafe:{user:{id:%d,first_name:'Юрич'}},platform:'ios',colorScheme:'dark',
ready(){},expand(){},close(){},openLink(u){},openTelegramLink(u){},openInvoice(){},setHeaderColor(){},setBackgroundColor(){},setBottomBarColor(){},
disableVerticalSwipes(){},BackButton:{show(){},hide(){},onClick(){},offClick(){}},HapticFeedback:{impactOccurred(){},notificationOccurred(){}}}};"""


def shoot():
    seed()
    base = f"http://127.0.0.1:{PORT}"
    import httpx
    h = {"X-Init-Data": init_data(UID, "Юрич")}
    httpx.put(f"{base}/api/admin/settings", headers=h, json={
        "status_page": [{"flag": "🇳🇱", "name": "Нидерланды", "state": "ok"}, {"flag": "🇩🇪", "name": "Германия", "state": "ok"},
                        {"flag": "🇫🇮", "name": "Финляндия", "state": "slow"}],
        "home_banner": {"enabled": True, "title": "−20% на 12 месяцев", "text": "Только до 11 января", "button": "Выбрать", "action": "plans"}})
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.getenv("PX_CHROME", "/root/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell"))
        for theme in ("lime", "sky", "graphite", "lime-light"):
            httpx.put(f"{base}/api/admin/settings", headers=h, json={"theme": {"name": theme.split("-")[0]}})
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
            ctx.route("**/telegram-web-app.js*", lambda r: r.fulfill(body="", content_type="text/javascript"))
            ctx.add_init_script((STUB % (json.dumps(init_data(UID, "Юрич")), UID)).replace("colorScheme:'dark'", "colorScheme:'%s'" % ("light" if "light" in theme else "dark")))
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
            pg.goto(base + "/?open=home"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(1400)
            pg.screenshot(path=str(OUT / f"{theme}-home.png"))
            if theme == "lime":
                for sheet in ("plans", "connect"):
                    pg.goto(base + f"/?open={sheet}"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(900)
                    pg.screenshot(path=str(OUT / f"{theme}-{sheet}.png"))
                pg.goto(base + "/?open=plans"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(700)
                pg.get_by_text("Тестовая оплата").click(); pg.get_by_role("button", name="Оплатить").click()
                pg.wait_for_timeout(1500); pg.screenshot(path=str(OUT / f"{theme}-success.png"))
                for o in ("friends", "profile", "license"):
                    pg.goto(base + f"/?open={o}"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(1000)
                    pg.screenshot(path=str(OUT / f"{theme}-{o}.png"))
            pg.goto(base + "/?open=admin"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(900)
            pg.screenshot(path=str(OUT / f"{theme}-admin.png"))
            if theme == "lime":
                for o in ("control",):
                    pg.goto(base + f"/?open={o}"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(1000)
                    pg.screenshot(path=str(OUT / f"{theme}-{o}.png"))
                    pg.locator(".tabbar").get_by_text("Лицензии").click(); pg.wait_for_timeout(900)
                    pg.screenshot(path=str(OUT / f"{theme}-control-lic.png"))
            if theme in ("lime", "lime-light"):
                pg.get_by_role("button", name="Конструктор").click(); pg.wait_for_timeout(500)
                pg.get_by_text("Главное меню").first.click(); pg.wait_for_timeout(700)
                pg.locator(".kb-b").nth(1).click(); pg.wait_for_timeout(300)
                pg.screenshot(path=str(OUT / f"{theme}-builder.png"))
                pg.goto(base + "/?open=admin"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(600)
                pg.get_by_role("button", name="Ещё").click(); pg.wait_for_timeout(300)
                pg.get_by_text("Система и обновления").click(); pg.wait_for_timeout(1500)
                pg.screenshot(path=str(OUT / f"{theme}-system.png"))
            print(theme, "errors:", errs[:5])
            ctx.close()
        b.close()


try:
    shoot()
finally:
    srv.terminate()
