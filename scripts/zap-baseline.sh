#!/usr/bin/env bash
# ZAP Baseline (пассивное сканирование) против СВОЕГО стенда, поднятого в Compose.
# Отчёт: docs/security/zap-baseline.html (+ zap-baseline.json для разбора).
#
#   ./scripts/zap-baseline.sh                       # клиент http://localhost:$FRONTEND_PORT
#   ZAP_TARGET=http://host.docker.internal:8000/ ./scripts/zap-baseline.sh
#
# Сканировать чужие системы без разрешения недопустимо.
# Код выхода: 0 — нет FAIL, 1 — есть FAIL (WARN не считается ошибкой, их разбор —
# в docs/security/owasp-review.md).

set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

COMPOSE=(docker compose -f deploy/docker-compose.yml)
ZAP_IMAGE="${ZAP_IMAGE:-ghcr.io/zaproxy/zaproxy:stable}"
FRONTEND_PORT="$(sed -n 's/^FRONTEND_PORT=//p' deploy/.env 2>/dev/null | tail -1)"
ZAP_TARGET="${ZAP_TARGET:-http://host.docker.internal:${FRONTEND_PORT:-8080}}"

"${COMPOSE[@]}" up -d --build --wait postgres backend frontend || exit 1

mkdir -p docs/security
docker run --rm \
  --add-host=host.docker.internal:host-gateway \
  -v "$ROOT/docs/security":/zap/wrk:rw \
  "$ZAP_IMAGE" zap-baseline.py \
  -t "$ZAP_TARGET" \
  -r zap-baseline.html \
  -J zap-baseline.json \
  -I
status=$?

echo "Отчёт: docs/security/zap-baseline.html (код выхода ZAP: $status)"
exit "$status"
