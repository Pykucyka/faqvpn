#!/usr/bin/env bash
# Установка FAQ VPN одной командой:
#   curl -fsSL https://raw.githubusercontent.com/Pykucyka/faqvpn/main/install.sh | sudo bash
set -euo pipefail
REPO="${FAQVPN_REPO:-Pykucyka/faqvpn}"
DIR="${FAQVPN_DIR:-/opt/faqvpn}"
[ "$(id -u)" = 0 ] || { echo "Запусти от root (sudo)"; exit 1; }
command -v apt-get >/dev/null || { echo "Нужен Ubuntu или Debian"; exit 1; }
command -v git >/dev/null || { apt-get update -qq && apt-get install -y -qq git curl >/dev/null; }
if [ -d "$DIR/.git" ]; then
  echo " FAQ VPN уже стоит в $DIR — запускаю мастер (настройки сохранятся)"
else
  [ -e "$DIR" ] && [ -n "$(ls -A "$DIR" 2>/dev/null)" ] && { echo "Папка $DIR не пустая. Укажи другую: FAQVPN_DIR=/opt/px"; exit 1; }
  TAG=$(curl -fsS -m 10 "https://api.github.com/repos/$REPO/releases/latest" | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p' || true)
  git clone -q ${TAG:+--branch "$TAG"} "https://github.com/$REPO.git" "$DIR" 2>/dev/null || git clone -q "https://github.com/$REPO.git" "$DIR"
fi
chmod +x "$DIR/cli/faqvpn"
ln -sf "$DIR/cli/faqvpn" /usr/local/bin/faqvpn
exec /usr/local/bin/faqvpn install </dev/tty
