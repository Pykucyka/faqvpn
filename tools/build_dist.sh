#!/usr/bin/env bash
# Сборка FAQ VPN для раздачи по лицензии: только байткод (.pyc, без исходников) + собранный кабинет.
#   tools/build_dist.sh 0.9.0  →  dist/faqvpn-<ver>.tar.gz
set -euo pipefail
V="${1:?версия}"
cd "$(dirname "$0")/.."
ROOT=$(pwd); OUT="$ROOT/dist"; TMP=$(mktemp -d)
PY="$ROOT/backend/.venv/bin/python"
mkdir -p "$OUT"
(cd webapp && npx vite build >/dev/null)
mkdir -p "$TMP/faqvpn/backend" "$TMP/faqvpn/webapp"
cp -r backend/app "$TMP/faqvpn/backend/app"
# компилируем в .pyc рядом с исходниками (legacy layout), затем удаляем .py
"$PY" -m compileall -b -q "$TMP/faqvpn/backend/app" >/dev/null
find "$TMP/faqvpn/backend/app" -name '*.py' -delete
find "$TMP/faqvpn/backend/app" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
cp backend/requirements.txt "$TMP/faqvpn/backend/"
cp -r backend/assets "$TMP/faqvpn/backend/assets"
cp -r webapp/dist "$TMP/faqvpn/webapp/dist"
cp CHANGELOG.md "$TMP/faqvpn/"; echo "$V" > "$TMP/faqvpn/VERSION"
tar czf "$OUT/faqvpn-$V.tar.gz" -C "$TMP" faqvpn
cp "$OUT/faqvpn-$V.tar.gz" "$OUT/faqvpn-latest.tar.gz"
rm -rf "$TMP"
echo "Собрано: $OUT/faqvpn-$V.tar.gz ($(du -h "$OUT/faqvpn-$V.tar.gz" | cut -f1))"
