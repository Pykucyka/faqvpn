#!/bin/bash
# Деплой демо-бота FAQ VPN. Использование: deploy/deploy.sh [root@HOST]
set -e
HOST=${1:-root@150.241.68.108}
cd "$(dirname "$0")/.."
(cd webapp && npx vite build >/dev/null)
ssh $HOST 'id faqvpn >/dev/null 2>&1 || useradd -r -s /usr/sbin/nologin -d /opt/faqvpn faqvpn; mkdir -p /opt/faqvpn/backend /opt/faqvpn/webapp/dist /opt/faqvpn-backups'
rsync -az --delete --exclude .venv --exclude data --exclude .env --exclude __pycache__ --exclude tests --exclude .pytest_cache backend/ $HOST:/opt/faqvpn/backend/
rsync -az --delete webapp/dist/ $HOST:/opt/faqvpn/webapp/dist/
rsync -az CHANGELOG.md $HOST:/opt/faqvpn/CHANGELOG.md
rsync -az deploy/faqvpn.service $HOST:/etc/systemd/system/faqvpn.service
ssh $HOST 'set -e; cd /opt/faqvpn/backend
  [ -d .venv ] || python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
  .venv/bin/python -m compileall -q app
  [ -f data/faqvpn.sqlite3 ] && sqlite3 data/faqvpn.sqlite3 ".backup /opt/faqvpn-backups/pre-deploy-$(date +%Y%m%d-%H%M%S).db" 2>/dev/null || true
  ls -1t /opt/faqvpn-backups/pre-deploy-*.db 2>/dev/null | tail -n +15 | xargs -r rm -f
  mkdir -p data && chown -R faqvpn:faqvpn /opt/faqvpn && chmod 600 .env
  systemctl daemon-reload && systemctl enable -q faqvpn && systemctl restart faqvpn
  sleep 3 && curl -fs localhost:8130/health && echo " deployed"
  # новый релиз — пост в «Новости» сообщества (один раз на версию)
  sudo -u faqvpn .venv/bin/python -m app.announce || true'
