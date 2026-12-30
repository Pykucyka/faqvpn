#!/usr/bin/env bash
# Выпуск версии: tools/release.sh 0.2.0
# Требует раздел «## 0.2.0» в CHANGELOG.md. Делает: версия → тесты → сборка кабинета → коммит → тег → GitHub Release с архивом.
set -euo pipefail
V="${1:?версия, например 0.2.0}"
cd "$(dirname "$0")/.."
grep -q "^## $V" CHANGELOG.md || { echo "Нет раздела ## $V в CHANGELOG.md"; exit 1; }
sed -i "s/^__version__ = .*/__version__ = \"$V\"/" backend/app/__init__.py
(cd backend && .venv/bin/python -m pytest -q -p no:cacheprovider >/dev/null) || { echo "Тесты упали"; exit 1; }
(cd webapp && npx vite build >/dev/null)
tar czf /tmp/webapp-dist.tar.gz -C webapp/dist .
git add -A
git -c user.name=Pykucyka -c user.email=179255607+Pykucyka@users.noreply.github.com commit -qm "FAQ VPN $V" || true
git tag -f "v$V"
git push -q origin HEAD
git push -q -f origin "v$V"
NOTES=$(awk -v v="$V" '$0 ~ "^## "v {f=1; next} /^## /{f=0} f' CHANGELOG.md)
gh release delete "v$V" -y >/dev/null 2>&1 || true
gh release create "v$V" /tmp/webapp-dist.tar.gz --title "FAQ VPN $V" --notes "$NOTES" --latest >/dev/null
echo "Выпущено: v$V"
