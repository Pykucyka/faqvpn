#!/usr/bin/env bash
# Установка Proxima одной командой:
#   curl -fsSL https://raw.githubusercontent.com/Pykucyka/proxima/main/install.sh | sudo bash
set -euo pipefail
REPO="${PROXIMA_REPO:-Pykucyka/proxima}"
DIR="${PROXIMA_DIR:-/opt/proxima}"
[ "$(id -u)" = 0 ] || { echo "Запусти от root (sudo)"; exit 1; }
command -v apt-get >/dev/null || { echo "Нужен Ubuntu или Debian"; exit 1; }
command -v git >/dev/null || { apt-get update -qq && apt-get install -y -qq git curl >/dev/null; }
if [ -d "$DIR/.git" ]; then
  echo " Proxima уже стоит в $DIR — запускаю мастер (настройки сохранятся)"
else
  [ -e "$DIR" ] && [ -n "$(ls -A "$DIR" 2>/dev/null)" ] && { echo "Папка $DIR не пустая. Укажи другую: PROXIMA_DIR=/opt/px"; exit 1; }
  TAG=$(curl -fsS -m 10 "https://api.github.com/repos/$REPO/releases/latest" | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p' || true)
  git clone -q ${TAG:+--branch "$TAG"} "https://github.com/$REPO.git" "$DIR" 2>/dev/null || git clone -q "https://github.com/$REPO.git" "$DIR"
fi
chmod +x "$DIR/cli/proxima"
ln -sf "$DIR/cli/proxima" /usr/local/bin/proxima
exec /usr/local/bin/proxima install </dev/tty
