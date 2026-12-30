"""Сайт в два клика: генерируем лендинг из настроек и выкладываем.

local  — на этот же сервер (Docker-установка: Caddy следит за папкой SITES_DIR и перечитывает конфиг сам);
remote — на другой сервер по SSH: ставим Caddy, кладём сайт, HTTPS выпускается автоматически.
Пароль/ключ SSH используется один раз и нигде не сохраняется.
"""
import asyncio
import html
import logging
import os
import socket
from pathlib import Path

from . import db, settings

log = logging.getLogger("site")
SITES_DIR = Path(os.environ["SITES_DIR"]) if os.getenv("SITES_DIR") else None  # общая папка с Caddy
SITES_ROOT_IN_CADDY = os.getenv("SITES_ROOT_IN_CADDY", "/srv/sites")  # как эту папку видит Caddy
THEMES_ALIAS = {"lime": "obsidian", "sky": "porcelain", "graphite": "aurora"}
THEMES = {
    "obsidian": {"bg": "#1b1b1b", "fg": "#ffffff", "muted": "#a3a3a3", "line": "rgba(255,255,255,.08)", "accent": "#d6f35a",
                 "card": "#262626", "font": "'Montserrat', system-ui, sans-serif"},
    "porcelain": {"bg": "#f6f7f9", "fg": "#0f1b2d", "muted": "#5b6577", "line": "#dfe3ea", "accent": "#2c55f0",
                  "card": "#ffffff", "font": "'Onest', system-ui, sans-serif"},
    "aurora": {"bg": "#0d0b1f", "fg": "#f1efff", "muted": "#a49fc6", "line": "#2a2550", "accent": "#8ef0cf",
               "card": "rgba(255,255,255,.05)", "font": "'Unbounded', system-ui, sans-serif"},
}


async def local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("1.1.1.1", 80))
            return s.getsockname()[0]
    except OSError:
        return ""


def render_landing(s: dict, plans: list[dict], bot: str) -> str:
    t = THEMES.get(THEMES_ALIAS.get(s["theme"]["name"], s["theme"]["name"]), THEMES["obsidian"])
    accent = s["theme"].get("accent") or t["accent"]
    e = html.escape
    link = f"https://t.me/{bot}"
    rows = "".join(
        f'<li><span class="pn">{e(p["name"])}</span><span class="pd">'
        f'{"безлимит" if not p["traffic_gb"] else str(p["traffic_gb"]) + " ГБ"} · до {p["devices"]} устройств</span>'
        f'<span class="pp">{p["price"]}{e(s["currency"])}</span></li>' for p in plans)
    faq = [("Как подключиться?", "Открой бота, нажми «Попробовать бесплатно» и следуй шагам — "
                                 "приложение и настройка займут пару минут."),
           ("Какие устройства?", "iPhone, Android, Windows, macOS и Linux. Одна подписка — несколько устройств."),
           ("Как оплатить?", "Прямо в Telegram: карта, СБП, криптовалюта или звёзды — что включено в боте."),
           ("Что если не работает?", "В кабинете есть пошаговая проверка, а поддержка отвечает в Telegram.")]
    faq_html = "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in faq)
    return f"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(s['brand'])}</title>
<meta name="description" content="{e(s['tagline'])}">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@400;600;700;800&family=Onest:wght@400;600;800&family=Unbounded:wght@500;700&display=swap" rel="stylesheet">
<style>
:root{{--bg:{t['bg']};--fg:{t['fg']};--mu:{t['muted']};--ln:{t['line']};--ac:{accent};--cd:{t['card']}}}
*{{box-sizing:border-box;margin:0}}body{{background:var(--bg);color:var(--fg);font:16px/1.6 {t['font']};
-webkit-font-smoothing:antialiased}}a{{color:inherit}}main{{max-width:980px;margin:0 auto;padding:0 24px}}
header{{display:flex;justify-content:space-between;align-items:center;padding:28px 0}}
.logo{{font-weight:800;letter-spacing:-.02em;font-size:20px}}
.cta{{display:inline-block;background:var(--ac);color:var(--bg);text-decoration:none;font-weight:700;
padding:14px 26px;border-radius:999px}}.cta:focus-visible{{outline:2px solid var(--fg);outline-offset:3px}}
.hero{{padding:12vh 0 10vh}}h1{{font-size:clamp(40px,8vw,88px);line-height:1;letter-spacing:-.04em;
font-weight:800;max-width:12ch}}.lead{{color:var(--mu);font-size:20px;max-width:46ch;margin:28px 0 36px}}
h2{{font-size:28px;letter-spacing:-.02em;margin:0 0 20px}}section{{padding:56px 0;border-top:1px solid var(--ln)}}
ul.plans{{list-style:none;padding:0}}ul.plans li{{display:grid;grid-template-columns:1fr auto;gap:2px 16px;
padding:18px 0;border-bottom:1px solid var(--ln)}}.pn{{font-weight:700;font-size:18px}}.pd{{color:var(--mu);
grid-row:2}}.pp{{grid-row:1/3;align-self:center;font-size:24px;font-weight:800;font-variant-numeric:tabular-nums}}
details{{border-bottom:1px solid var(--ln);padding:16px 0}}summary{{cursor:pointer;font-weight:600}}
details p{{color:var(--mu);margin-top:8px;max-width:60ch}}footer{{color:var(--mu);font-size:14px;padding:40px 0 60px;
display:flex;gap:24px;flex-wrap:wrap}}
@media (prefers-reduced-motion:no-preference){{h1{{animation:in .9s cubic-bezier(.16,1,.3,1) both}}
@keyframes in{{from{{opacity:0;transform:translateY(16px)}}}}}}
</style></head><body><main>
<header><span class="logo">{e(s['brand'])}</span><a class="cta" href="{link}">Открыть в Telegram</a></header>
<div class="hero"><h1>{e(s['tagline'])}</h1><p class="lead">Подключение за минуту прямо в Telegram.
{('Попробуй ' + str(s['trial_days']) + ' дн. бесплатно — без карты.') if s['trial_enabled'] else ''}</p>
<a class="cta" href="{link}?start=src_site">Попробовать</a></div>
<section><h2>Тарифы</h2><ul class="plans">{rows}</ul></section>
<section><h2>Вопросы</h2>{faq_html}</section>
<footer><span>© {e(s['brand'])}</span><a href="/terms.html">Соглашение</a><a href="/privacy.html">Конфиденциальность</a>
<a href="{e(s['support_url'])}">Поддержка</a></footer></main></body></html>"""


def render_doc(s: dict, title: str, body: str) -> str:
    t = THEMES.get(s["theme"]["name"], THEMES["obsidian"])
    return (f'<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title><style>body{{background:'
            f'{t["bg"]};color:{t["fg"]};font:16px/1.7 system-ui;max-width:720px;margin:0 auto;padding:40px 24px}}'
            f'a{{color:inherit}}</style><p><a href="/">← {html.escape(s["brand"])}</a></p>{body}</html>')


async def _set(**kw) -> None:
    s = await settings.get()
    site = {**s["site"], **kw}
    await settings.update({"site": site})


async def _log(line: str) -> None:
    s = await settings.get()
    text = (s["site"].get("log", "") + line + "\n")[-4000:]
    await _set(log=text)


def _caddy(domain: str, root: str) -> str:
    return (f"{domain} {{\n\troot * {root}\n\tencode zstd gzip\n\tfile_server\n\theader -Server\n"
            f"\theader Strict-Transport-Security \"max-age=31536000\"\n}}\n")


async def _files() -> dict[str, str]:
    s = await settings.get()
    plans = await db.all("SELECT * FROM plans WHERE active=1 ORDER BY sort,id")
    bot = (await db.kv_get("bot_me", {})).get("username", "")
    return {"index.html": render_landing(s, plans, bot),
            "terms.html": render_doc(s, "Соглашение", s["docs"]["terms"]),
            "privacy.html": render_doc(s, "Конфиденциальность", s["docs"]["privacy"])}


async def _dns_ok(domain: str, ip: str) -> bool:
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(domain, 443, family=socket.AF_INET)
    except socket.gaierror:
        return False
    return ip in {i[4][0] for i in infos}


async def deploy_local(domain: str) -> None:
    if not SITES_DIR or not SITES_DIR.is_dir():
        raise RuntimeError("Выкладка на этот сервер работает в Docker-установке (папка sites смонтирована в Caddy). "
                           "Выбери «Другой сервер» или установи через install.sh.")
    root = SITES_DIR / domain
    root.mkdir(parents=True, exist_ok=True)
    for name, content in (await _files()).items():
        (root / name).write_text(content, encoding="utf-8")
    (SITES_DIR / f"{domain}.caddy").write_text(_caddy(domain, f"{SITES_ROOT_IN_CADDY}/{domain}"), encoding="utf-8")
    await _log("Файлы сайта записаны, Caddy подхватит их за пару секунд и выпустит сертификат.")


INSTALL_CADDY = r"""set -e
if ! command -v caddy >/dev/null; then
  apt-get update -qq && apt-get install -y -qq debian-keyring debian-archive-keyring apt-transport-https curl gnupg >/dev/null
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg --yes
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -qq && apt-get install -y -qq caddy >/dev/null
fi
mkdir -p /etc/caddy/sites /var/www
grep -q 'import sites/\*' /etc/caddy/Caddyfile 2>/dev/null || echo 'import sites/*.caddy' >> /etc/caddy/Caddyfile
command -v ufw >/dev/null && ufw status | grep -q active && { ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null; } || true
echo caddy-ok
"""


async def deploy_remote(p: dict) -> None:
    import asyncssh

    domain, host = p["domain"], p["host"]
    if not await _dns_ok(domain, host):
        await _log(f"⚠️ Домен {domain} пока не указывает на {host}. Сайт выложу, а HTTPS включится, "
                   f"когда A-запись обновится.")
    # Ключ сервера запоминаем при первом развёртывании и дальше требуем совпадения (защита от подмены сервера).
    pinned = (await db.kv_get("site_hostkeys", {})).get(f"{host}:{p['port'] or 22}")
    known = ([asyncssh.import_public_key(pinned)], [], []) if pinned else None
    kw = {"username": p["user"] or "root", "port": p["port"] or 22, "known_hosts": known, "connect_timeout": 20}
    if p.get("key"):
        kw["client_keys"] = [asyncssh.import_private_key(p["key"])]
    else:
        kw["password"] = p["password"]
    await _log(f"Подключаюсь к {host}…")
    # Сервер новый, его ключа ещё нигде нет — принимаем при первом входе и показываем отпечаток в журнале,
    # чтобы владелец мог сверить его с панелью хостера.
    async with asyncssh.connect(host, **kw) as conn:
        key = conn.get_server_host_key()
        await _log(f"Ключ сервера: {key.get_fingerprint('sha256') if key else 'неизвестен'}"
                   f"{' (совпал с запомненным)' if pinned else ' — запомнил, при следующих выкладках сверю'}")
        if key and not pinned:
            keys = await db.kv_get("site_hostkeys", {})
            keys[f"{host}:{p['port'] or 22}"] = key.export_public_key().decode()
            await db.kv_set("site_hostkeys", keys)
        await _log("Ставлю Caddy (если его нет)…")
        r = await conn.run(INSTALL_CADDY, check=False)
        if "caddy-ok" not in (r.stdout or ""):
            raise RuntimeError(f"Не удалось поставить Caddy: {(r.stderr or '')[-300:]}")
        root = f"/var/www/{domain}"
        await conn.run(f"mkdir -p {root}", check=True)
        async with conn.start_sftp_client() as sftp:
            for name, content in (await _files()).items():
                async with sftp.open(f"{root}/{name}", "w") as f:
                    await f.write(content)
            async with sftp.open(f"/etc/caddy/sites/{domain}.caddy", "w") as f:
                await f.write(_caddy(domain, root))
        await _log("Перезапускаю Caddy…")
        r = await conn.run("caddy validate --config /etc/caddy/Caddyfile >/dev/null 2>&1 && systemctl reload caddy "
                           "&& echo reload-ok", check=False)
        if "reload-ok" not in (r.stdout or ""):
            raise RuntimeError(f"Конфиг Caddy не прошёл проверку: {(r.stderr or '')[-300:]}")


async def _run(p: dict) -> None:
    domain = p["domain"].lower().strip()
    await _set(domain=domain, server=p["host"] if p["target"] == "remote" else "этот сервер", status="running", log="")
    try:
        if p["target"] == "remote":
            await deploy_remote({**p, "domain": domain})
        else:
            await deploy_local(domain)
        await _log(f"✅ Готово: https://{domain}")
        await _set(status="done")
    except Exception as e:  # noqa: BLE001
        log.exception("site deploy")
        await _log(f"❌ {e}")
        await _set(status="error")


async def start(p: dict) -> None:
    asyncio.create_task(_run(p))
