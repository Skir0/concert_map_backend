#!/usr/bin/env bash
# Проверка безопасности ConcertMap одной командой (docs/security/owasp-review.md).
#
#   ./scripts/security-check.sh           # все проверки
#   ./scripts/security-check.sh --save    # то же + вывод в docs/security/security-check.txt
#   ./scripts/security-check.sh --down    # после проверок остановить стенд
#
# Шаги: стенд Docker Compose → проверки работающего API (curl) → автотесты доступа
# → зависимости backend (pip-audit) и frontend (npm audit) → образы (Trivy)
# → секреты в истории Git (Gitleaks). ZAP Baseline — отдельно: scripts/zap-baseline.sh.
#
# Выполняются все шаги; в конце — сводка. Код выхода 1, если упал тест или найдена
# критичная или высокая уязвимость. Нужны только Docker и curl.
#
# Переменные: FRONTEND_DIR (по умолчанию ../concert_map_frontend), BACKEND_URL
# (по умолчанию http://localhost:$BACKEND_PORT), TRIVY_IMAGE, GITLEAKS_IMAGE.

set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

SAVE=0
DOWN=0
for arg in "$@"; do
  case "$arg" in
    --save) SAVE=1 ;;
    --down) DOWN=1 ;;
    -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
    *) echo "Неизвестный параметр: $arg" >&2; exit 2 ;;
  esac
done

if [ "$SAVE" = 1 ]; then
  REPORT="$ROOT/docs/security/security-check.txt"
  exec > >(tee "$REPORT") 2>&1
fi

COMPOSE=(docker compose -f deploy/docker-compose.yml)
ENV_FILE="deploy/.env"
FRONTEND_DIR="${FRONTEND_DIR:-$ROOT/../concert_map_frontend}"
TRIVY_IMAGE="${TRIVY_IMAGE:-aquasec/trivy:0.58.1}"
GITLEAKS_IMAGE="${GITLEAKS_IMAGE:-zricethezav/gitleaks:v8.21.2}"
PIP_AUDIT_VERSION="${PIP_AUDIT_VERSION:-2.7.3}"
NODE_IMAGE="${NODE_IMAGE:-node:22-alpine}"

env_value() {  # значение переменной из deploy/.env без вывода секретов
  sed -n "s/^$1=//p" "$ENV_FILE" 2>/dev/null | tail -1
}
BACKEND_PORT="$(env_value BACKEND_PORT)"
BACKEND_URL="${BACKEND_URL:-http://localhost:${BACKEND_PORT:-8000}}"

RESULTS=()
FAILED=0

section() { printf '\n========== %s ==========\n' "$1"; }
record() {   # record <PASS|FAIL|SKIP> <шаг> [подробности]
  RESULTS+=("$(printf '%-5s %s%s' "$1" "$2" "${3:+ — $3}")")
  [ "$1" = FAIL ] && FAILED=1
  return 0
}
run_step() {  # run_step <шаг> <команда...>
  local name="$1"; shift
  if "$@"; then record PASS "$name"; else record FAIL "$name" "код выхода $?"; fi
}

echo "ConcertMap security check"
echo "Дата:      $(date '+%Y-%m-%d %H:%M:%S %Z')"
echo "Коммит:    $(git rev-parse --short HEAD 2>/dev/null)$(git diff --quiet HEAD 2>/dev/null || echo ' (+ незакоммиченные изменения)')"
echo "Docker:    $(docker version --format '{{.Server.Version}}' 2>/dev/null || echo 'недоступен')"
echo "API:       $BACKEND_URL"

if ! docker info >/dev/null 2>&1; then
  echo "Docker не запущен" >&2
  exit 1
fi
if [ ! -f "$ENV_FILE" ]; then
  echo "Нет $ENV_FILE: скопируйте deploy/.env.example и заполните" >&2
  exit 1
fi

# ---------------------------------------------------------------------------
section "1. Стенд: docker compose up (postgres, backend)"
if "${COMPOSE[@]}" build --pull postgres backend && "${COMPOSE[@]}" up -d --wait postgres backend; then
  record PASS "Стенд поднят, healthcheck backend пройден"
else
  record FAIL "Стенд не поднялся"
  printf '%s\n' "${RESULTS[@]}"
  exit 1
fi

# ---------------------------------------------------------------------------
section "2. Работающий API: негативные запросы (curl)"
API_FAIL=0
expect() {  # expect <ожидаемый код> <описание> <аргументы curl...>
  local want="$1" what="$2"; shift 2
  local got
  got="$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 "$@")"
  if [ "$got" = "$want" ]; then
    printf '  ok    %s → %s\n' "$what" "$got"
  else
    printf '  FAIL  %s → %s (ожидалось %s)\n' "$what" "$got" "$want"
    API_FAIL=1
  fi
}
COOKIE=users_access_token
ALG_NONE="eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0.eyJzdWIiOiIxIiwiZXhwIjo0MTAyNDQ0ODAwfQ."
FORGED="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxIiwiZXhwIjo0MTAyNDQ0ODAwfQ.c2lnbmF0dXJlLWZyb20tYW5vdGhlci1rZXk"

expect 200 "GET /api/health" "$BACKEND_URL/api/health"
expect 401 "GET /api/auth/me без cookie" "$BACKEND_URL/api/auth/me"
expect 401 "GET /api/admin/users без cookie" "$BACKEND_URL/api/admin/users"
expect 401 "POST /api/sync/timepad без cookie" -X POST "$BACKEND_URL/api/sync/timepad"
expect 401 "GET /api/support/chats/1 без cookie" "$BACKEND_URL/api/support/chats/1"
expect 401 "JWT с alg=none" -H "Cookie: $COOKIE=$ALG_NONE" "$BACKEND_URL/api/auth/me"
expect 401 "JWT с чужой подписью" -H "Cookie: $COOKIE=$FORGED" "$BACKEND_URL/api/admin/users"
expect 401 "Вход демо-админом admin@example.com / admin1234 (SEC-01)" \
  -X POST -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.com","password":"admin1234"}' "$BACKEND_URL/api/auth/login"
expect 422 "Регистрация с лишним полем roles (массовое присваивание)" \
  -X POST -H 'Content-Type: application/json' \
  -d '{"name":"M","age":20,"city":"X","email":"mass-assign@example.com","password":"p","roles":["admin"]}' \
  "$BACKEND_URL/api/auth/register"
expect 422 "GET /api/db/events/?limit=100000" "$BACKEND_URL/api/db/events/?limit=100000"
expect 200 "Поиск со спецсимволами ' \" -- <script>" -G \
  --data-urlencode "q=' \" -- <script>alert(1)</script>" "$BACKEND_URL/api/search"

BRUTE_EMAIL="brute-$(date +%s)@example.com"
for _ in 1 2 3 4 5; do
  curl -s -o /dev/null --max-time 15 -X POST -H 'Content-Type: application/json' \
    -d "{\"email\":\"$BRUTE_EMAIL\",\"password\":\"wrong-password\"}" "$BACKEND_URL/api/auth/login"
done
expect 429 "6-й неверный пароль подряд для одного email (SEC-02)" \
  -X POST -H 'Content-Type: application/json' \
  -d "{\"email\":\"$BRUTE_EMAIL\",\"password\":\"wrong-password\"}" "$BACKEND_URL/api/auth/login"

CORS_HEADER="$(curl -s -o /dev/null -D - --max-time 15 -X OPTIONS \
  -H 'Origin: https://evil.example' -H 'Access-Control-Request-Method: GET' \
  "$BACKEND_URL/api/auth/me" | tr -d '\r' | grep -i '^access-control-allow-origin:' || true)"
if [ -z "$CORS_HEADER" ]; then
  echo "  ok    CORS: чужой Origin https://evil.example не разрешён"
else
  echo "  FAIL  CORS: чужому Origin ответили '$CORS_HEADER'"; API_FAIL=1
fi

PG_PORTS="$("${COMPOSE[@]}" port postgres 5432 2>/dev/null || true)"
case "$PG_PORTS" in
  ""|127.0.0.1:*) echo "  ok    PostgreSQL снаружи недоступен (опубликован: ${PG_PORTS:-нет}) (SEC-03)" ;;
  *) echo "  FAIL  PostgreSQL опубликован на всех интерфейсах: $PG_PORTS"; API_FAIL=1 ;;
esac

if [ "$API_FAIL" = 0 ]; then record PASS "Негативные запросы к API"; else record FAIL "Негативные запросы к API"; fi

# ---------------------------------------------------------------------------
section "3. Автотесты доступа (сервис access-tests, профиль test)"
"${COMPOSE[@]}" exec -T postgres sh -c \
  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "SELECT 1 FROM pg_database WHERE datname = '"'"'concerts_test'"'"'" | grep -q 1 || createdb -U "$POSTGRES_USER" concerts_test'
run_step "Автотесты доступа (матрица доступа)" \
  "${COMPOSE[@]}" --profile test run --rm access-tests

# ---------------------------------------------------------------------------
section "4. Зависимости backend: pip-audit по пакетам образа"
run_step "pip-audit (backend)" docker run --rm --entrypoint sh concertmap-backend:local -c \
  "pip install -q --disable-pip-version-check --root-user-action=ignore pip-audit==$PIP_AUDIT_VERSION >/dev/null \
   && pip-audit --progress-spinner off --skip-editable"

section "5. Зависимости frontend: npm audit --audit-level=high"
# Блокирует выпуск: зависимости, попадающие в сборку (--omit=dev).
# Инструменты разработки (vitest, eslint) в образ не попадают: их аудит выводится
# для сведения, открытые находки — принятый риск SEC-20 в owasp-review.md.
if [ -f "$FRONTEND_DIR/package-lock.json" ]; then
  npm_audit() {
    docker run --rm -v "$FRONTEND_DIR":/app:ro -w /app -e npm_config_cache=/tmp/npm \
      -e npm_config_update_notifier=false "$NODE_IMAGE" npm audit "$@"
  }
  run_step "npm audit --omit=dev (frontend, production)" npm_audit --omit=dev --audit-level=high
  echo "--- Для сведения: все зависимости, включая dev ---"
  npm_audit --audit-level=high | tail -25 || true
else
  record SKIP "npm audit (frontend)" "нет $FRONTEND_DIR/package-lock.json"
fi

# ---------------------------------------------------------------------------
section "6. Образы: Trivy --severity CRITICAL,HIGH"
# --ignore-unfixed: уязвимости базового образа без выпущенного исправления
# обновлением не закрываются; они учитываются в реестре рисков.
# .trivyignore.yaml: принятые находки, каждая с обоснованием (SEC-21).
trivy_scan() {  # trivy_scan <образ> [доп. параметры trivy]
  local image="$1"; shift
  docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
    -v concertmap-trivy-cache:/root/.cache/ \
    -v "$ROOT/.trivyignore.yaml":/trivyignore.yaml:ro "$TRIVY_IMAGE" image \
    --severity CRITICAL,HIGH --ignore-unfixed --exit-code 1 --scanners vuln \
    --ignorefile /trivyignore.yaml --no-progress "$@" "$image"
}
run_step "Trivy concertmap-backend:local" trivy_scan concertmap-backend:local
if [ ! -d "$FRONTEND_DIR" ]; then
  record SKIP "Trivy concertmap-frontend:local" "нет $FRONTEND_DIR"
elif "${COMPOSE[@]}" build --pull frontend >/dev/null 2>&1; then
  run_step "Trivy concertmap-frontend:local" trivy_scan concertmap-frontend:local
else
  record FAIL "Сборка образа frontend"
fi
# Образ deploy/postgres: обновления Debian, gosu удалён, сервер работает от
# пользователя postgres (SEC-21 в docs/security/owasp-review.md).
run_step "Trivy concertmap-postgres:16" trivy_scan concertmap-postgres:16

# ---------------------------------------------------------------------------
section "7. Секреты во всей истории Git: Gitleaks"
gitleaks_scan() {  # gitleaks_scan <название> <каталог репозитория>
  local name="$1" repo="$2" out status commits
  out="$(docker run --rm -v "$repo":/repo:ro \
    -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e GIT_CONFIG_VALUE_0='*' \
    "$GITLEAKS_IMAGE" detect --source /repo --redact --no-banner -v 2>&1)"
  status=$?
  echo "$out"
  commits="$(echo "$out" | sed -n 's/.*[^0-9]\([0-9][0-9]*\) commits scanned.*/\1/p' | tail -1)"
  if [ -z "$commits" ] || [ "$commits" -eq 0 ]; then
    record FAIL "Gitleaks $name" "просмотрено 0 коммитов — проверка пустая"
  elif [ "$status" -ne 0 ]; then
    record FAIL "Gitleaks $name" "найдены секреты, коммитов: $commits"
  else
    record PASS "Gitleaks $name" "коммитов: $commits"
  fi
}
gitleaks_scan backend "$ROOT"
if [ -d "$FRONTEND_DIR/.git" ]; then
  gitleaks_scan frontend "$(cd "$FRONTEND_DIR" && pwd)"
else
  record SKIP "Gitleaks frontend" "нет $FRONTEND_DIR/.git"
fi

# ---------------------------------------------------------------------------
if [ "$DOWN" = 1 ]; then
  section "Остановка стенда"
  "${COMPOSE[@]}" down
fi

section "Итог"
printf '%s\n' "${RESULTS[@]}"
if [ "$FAILED" = 0 ]; then
  echo "РЕЗУЛЬТАТ: ПРОЙДЕНО"
else
  echo "РЕЗУЛЬТАТ: НЕ ПРОЙДЕНО"
fi
exit "$FAILED"
