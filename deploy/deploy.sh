#!/bin/bash
# Деплой демо-бота Proxima. Использование: deploy/deploy.sh [root@HOST]
set -e
HOST=${1:-root@191.44.108.134}
cd "$(dirname "$0")/.."
(cd webapp && npx vite build >/dev/null)
ssh $HOST 'id proxima >/dev/null 2>&1 || useradd -r -s /usr/sbin/nologin -d /opt/proxima proxima; mkdir -p /opt/proxima/backend /opt/proxima/webapp/dist /opt/proxima-backups'
rsync -az --delete --exclude .venv --exclude data --exclude .env --exclude __pycache__ --exclude tests --exclude .pytest_cache backend/ $HOST:/opt/proxima/backend/
rsync -az --delete webapp/dist/ $HOST:/opt/proxima/webapp/dist/
rsync -az CHANGELOG.md $HOST:/opt/proxima/CHANGELOG.md
rsync -az deploy/proxima.service $HOST:/etc/systemd/system/proxima.service
ssh $HOST 'set -e; cd /opt/proxima/backend
  [ -d .venv ] || python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
  .venv/bin/python -m compileall -q app
  [ -f data/proxima.sqlite3 ] && sqlite3 data/proxima.sqlite3 ".backup /opt/proxima-backups/pre-deploy-$(date +%Y%m%d-%H%M%S).db" 2>/dev/null || true
  ls -1t /opt/proxima-backups/pre-deploy-*.db 2>/dev/null | tail -n +15 | xargs -r rm -f
  mkdir -p data && chown -R proxima:proxima /opt/proxima && chmod 600 .env
  systemctl daemon-reload && systemctl enable -q proxima && systemctl restart proxima
  sleep 3 && curl -fs localhost:8130/health && echo " deployed"
  # новый релиз — пост в «Новости» сообщества (один раз на версию)
  sudo -u proxima .venv/bin/python -m app.announce || true'
