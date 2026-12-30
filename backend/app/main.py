import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, bot, config, db, scheduler, settings, tg
from .routes import admin_api, app_api, control, hooks

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("faqvpn")
DEFAULT_MEDIA = config.BASE / "assets"


def _install_default_media() -> None:
    """Стартовая гифка главного экрана — копия из assets в папку медиа (её можно заменить в конструкторе)."""
    dst = config.MEDIA_DIR / "default"
    dst.mkdir(parents=True, exist_ok=True)
    for f in DEFAULT_MEDIA.glob("*"):
        target = dst / f.name
        if f.is_file() and not target.exists():
            target.write_bytes(f.read_bytes())


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.conn()
    await settings.seed()
    _install_default_media()
    tasks = []
    if config.BOT_TOKEN:
        try:
            await bot.setup()
            if config.PUBLIC_URL:
                await tg.call("setWebhook", url=config.PUBLIC_URL + hooks.tg_path(), secret_token=hooks.tg_secret(),
                              allowed_updates=["message", "callback_query", "pre_checkout_query", "my_chat_member"],
                              drop_pending_updates=False)
            else:
                tasks.append(asyncio.create_task(tg.poll(bot.handle)))
        except Exception:
            log.exception("bot setup failed")
    tasks.append(asyncio.create_task(scheduler.loop()))
    from . import license
    tasks.append(asyncio.create_task(license.loop()))
    if config.CONTROL_BOT_TOKEN and license.SERVER:
        from . import control_bot
        try:
            await control_bot.setup()
            tasks.append(asyncio.create_task(control_bot.poll()))
        except Exception:
            log.exception("control bot setup failed")
    if config.BOT_TOKEN:
        from . import announce, updates
        tasks.append(asyncio.create_task(updates.report_after_restart()))
        tasks.append(asyncio.create_task(announce.auto()))
    log.info("FAQ VPN %s started%s", __version__, " (demo)" if config.DEMO_MODE else "")
    yield
    for t in tasks:
        t.cancel()
    await db.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

@app.middleware("http")
async def security_headers(request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    return resp
app.include_router(app_api.router)
app.include_router(app_api.public)
app.include_router(control.router)
app.include_router(admin_api.router)
app.include_router(hooks.router)
app.mount("/media", StaticFiles(directory=config.MEDIA_DIR), name="media")


@app.get("/health")
async def health():
    return {"ok": True, "version": __version__}


@app.exception_handler(Exception)
async def crash(request, exc):  # noqa: ARG001
    log.exception("unhandled")
    return JSONResponse({"detail": "Внутренняя ошибка, попробуй ещё раз"}, status_code=500)


if config.WEBAPP_DIST.exists():
    app.mount("/assets", StaticFiles(directory=config.WEBAPP_DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    async def spa(path: str):
        target = (config.WEBAPP_DIST / path).resolve()
        if path and target.is_file() and config.WEBAPP_DIST.resolve() in target.parents:
            return FileResponse(target)
        return FileResponse(config.WEBAPP_DIST / "index.html", headers={"Cache-Control": "no-cache"})
