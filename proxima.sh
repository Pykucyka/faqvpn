#!/usr/bin/env bash
# Proxima: установка и обслуживание.  ./proxima.sh install | update | logs | backup | restart | status
set -euo pipefail
cd "$(dirname "$0")"
c() { printf '\033[1;33m%s\033[0m\n' "$*"; }
need_docker() {
  command -v docker >/dev/null || { c "Ставлю Docker…"; curl -fsSL https://get.docker.com | sh; }
  docker compose version >/dev/null 2>&1 || { echo "Нужен docker compose v2"; exit 1; }
}
case "${1:-help}" in
  install)
    need_docker
    if [ ! -f .env ]; then
      read -rp "Токен бота (@BotFather): " TOKEN
      read -rp "Твой Telegram ID (админ): " ADMIN
      read -rp "Домен кабинета (A-запись на этот сервер): " DOMAIN
      sed -e "s|^BOT_TOKEN=.*|BOT_TOKEN=$TOKEN|" -e "s|^ADMIN_IDS=.*|ADMIN_IDS=$ADMIN|" \
          -e "s|^DOMAIN=.*|DOMAIN=$DOMAIN|" -e "s|^PUBLIC_URL=.*|PUBLIC_URL=https://$DOMAIN|" \
          -e "s|^SECRET=.*|SECRET=$(openssl rand -hex 24)|" .env.example > .env
      chmod 600 .env
    fi
    mkdir -p data sites
    docker compose up -d --build
    c "Готово. Открой бота и нажми /start, админка — команда /admin."
    ;;
  update)
    ./proxima.sh backup
    git pull --ff-only
    docker compose up -d --build
    docker compose exec -T proxima python -m app.announce >/dev/null 2>&1 || true
    c "Обновлено до $(grep -m1 -oE '^## [0-9.]+' CHANGELOG.md | cut -c4-)"
    ;;
  backup)
    mkdir -p backups
    [ -f data/proxima.sqlite3 ] && docker compose exec -T proxima python -c "import sqlite3;s=sqlite3.connect('/data/proxima.sqlite3');d=sqlite3.connect('/data/backup.sqlite3');s.backup(d)" \
      && mv data/backup.sqlite3 "backups/proxima-$(date +%Y%m%d-%H%M%S).sqlite3" && c "Бэкап в backups/"
    ls -1t backups/*.sqlite3 2>/dev/null | tail -n +31 | xargs -r rm -f
    ;;
  logs) docker compose logs -f --tail 100 proxima ;;
  restart) docker compose restart proxima ;;
  status) docker compose ps ;;
  *) echo "Использование: ./proxima.sh install | update | logs | backup | restart | status" ;;
esac
