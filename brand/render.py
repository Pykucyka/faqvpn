"""Рендер бренд-медиа: hello.mp4 (гифка главного экрана), avatar.png/mp4 (аватарка бота).
Запуск: /root/netofnets/backend/.venv/bin/python brand/render.py [hello] [avatar]"""
import os, subprocess, sys, tempfile
from playwright.sync_api import sync_playwright

EXE = os.getenv("PX_CHROME", "/root/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell")
HERE = os.path.dirname(os.path.abspath(__file__))


def frames(page, sel, n, out):
    for i in range(n):
        page.evaluate(f"render({i / n})")
        page.locator(sel).screenshot(path=f"{out}/f{i:04d}.png")


def mp4(src, dst, fps, size, crf=22):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", f"{src}/f%04d.png",
                    "-vf", f"scale={size}:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "slow",
                    "-crf", str(crf), "-movflags", "+faststart", "-an", dst], check=True)


what = sys.argv[1:] or ["banner", "avatar"]
with sync_playwright() as p:
    br = p.chromium.launch(executable_path=EXE, args=["--allow-file-access-from-files"])
    if "hello" in what:
        pg = br.new_page(viewport={"width": 1280, "height": 720})
        pg.goto(f"file://{HERE}/hello.html"); pg.wait_for_timeout(800)
        pg.evaluate("render(0.15)"); pg.locator("#stage").screenshot(path=f"{HERE}/hello.png")
        with tempfile.TemporaryDirectory() as d:
            frames(pg, "#stage", 150, d)
            mp4(d, f"{HERE}/hello.mp4", 30, "960:540")
    if "banner" in what:
        pg = br.new_page(viewport={"width": 1280, "height": 720})
        pg.goto(f"file://{HERE}/banner.html"); pg.wait_for_timeout(800)
        pg.evaluate("render(0.7)"); pg.locator("#stage").screenshot(path=f"{HERE}/banner.png")
        with tempfile.TemporaryDirectory() as d:
            frames(pg, "#stage", 120, d)
            mp4(d, f"{HERE}/banner.mp4", 30, "1280:720", 20)
    if "avatar" in what:
        pg = br.new_page(viewport={"width": 800, "height": 800})
        pg.goto(f"file://{HERE}/avatar.html"); pg.wait_for_timeout(500)
        pg.evaluate("render(0.1)"); pg.locator("#s").screenshot(path=f"{HERE}/avatar.png")
        with tempfile.TemporaryDirectory() as d:
            frames(pg, "#s", 90, d)
            mp4(d, f"{HERE}/avatar.mp4", 30, "800:800", 24)
    br.close()
print("ok")
