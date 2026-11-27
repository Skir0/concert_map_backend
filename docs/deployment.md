# Развёртывание

## Состав

| Файл | Назначение |
| ---- | ---------- |
| `Dockerfile` | Образ backend: Python 3.14, зависимости, миграции, Uvicorn |
| `deploy/docker-compose.yml` | PostgreSQL 16 и backend |
| `deploy/.env.example` | Шаблон переменных окружения для Compose |
| `.dockerignore` | Исключает `.env`, тесты, документацию и `deploy/` из контекста сборки |

Клиентское приложение в этот Compose не входит: оно ведётся в отдельном
репозитории и обращается к API по контракту `api/openapi.yaml`.

## Требования

- Docker Engine 24+ с Docker Compose v2;
- свободный порт `8000` (backend) и `5432` (PostgreSQL) или другие значения
  `BACKEND_PORT`/`POSTGRES_PORT`;
- доступ к Timepad API и токен в `TIMEPAD_TOKEN`; базовый URL интеграции —
  `https://api.timepad.ru/v1`.

## Быстрый старт

```bash
cd deploy
cp .env.example .env
# отредактируйте .env: пароль PostgreSQL, JWT_SECRET_KEY, MAIL_*, ADMIN_EMAIL
docker compose up --build
```

Проверка:

```bash
curl http://localhost:8000/api/health
# {"status":"ok"}
```

Swagger UI — <http://localhost:8000/docs>, ReDoc — <http://localhost:8000/redoc>.

Остановка:

```bash
docker compose down
```

Удаление базы вместе с томом (все данные будут потеряны):

```bash
docker compose down -v
```

## Сервисы

| Сервис | Образ | Порт | Данные |
| ------ | ----- | ---- | ------ |
| `postgres` | `postgres:16` | `POSTGRES_PORT:5432` | том `postgres_data` |
| `backend` | сборка из `Dockerfile` | `BACKEND_PORT:8000` | без тома |

Backend стартует только после healthcheck PostgreSQL. При старте выполняется
`alembic upgrade head`, затем запускается Uvicorn на `0.0.0.0:8000`.

После применения миграций на чистой базе автоматически добавляются демо-данные
для разработки: три пользователя, два события, две группы, заявки, связь
event-admin с событиями, предложение события и записи опыта/синхронизации.
Seed-миграция выполняется один раз для конкретной базы и пропускается, если
демо-пользователи уже существуют. Данные для входа:

| Email | Пароль | Роль |
| --- | --- | --- |
| `admin@example.com` | `admin1234` | `admin` |
| `user@example.com` | `user1234` | `user` |
| `event-admin@example.com` | `eventadmin1234` | `event-admin` |

Это тестовые учётные записи — не используйте их в рабочей среде.

Event-admin управляет новостями только закреплённых событий, admin имеет
глобальный доступ, а обычный user может только читать новости доступных ему
событий через `/api/users/me/news`. Пример создания новости:

```bash
curl -X POST http://localhost:8000/api/event-admin/events/1/news \
  -H 'Content-Type: application/json' \
  -H 'Cookie: users_access_token=<cookie-after-login>' \
  -d '{"title":"Изменение времени начала","url":"https://example.com/news"}'
```

Примеры чтения, изменения и удаления находятся в
[`tests/endpoints.http`](../tests/endpoints.http).

## Переменные окружения

| Переменная | Обязательна | Назначение |
| ---------- | :---------: | ---------- |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | да | База и учётная запись PostgreSQL |
| `POSTGRES_PORT` | нет | Порт PostgreSQL на хосте, по умолчанию `5432` |
| `BACKEND_PORT` | нет | Порт backend на хосте, по умолчанию `8000` |
| `DATABASE_URL` | да | asyncpg-подключение приложения |
| `ALEMBIC_DATABASE_URL` | да | psycopg2-подключение Alembic |
| `JWT_SECRET_KEY` | да | Секрет подписи JWT, не короче 32 символов |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | нет | Срок жизни токена, по умолчанию `60` |
| `AUTH_COOKIE_SECURE` | нет | `true` — cookie только по HTTPS; для локального HTTP — `false` |
| `BASE_URL` | нет | Базовый адрес для ссылок в письмах, по умолчанию `http://localhost:8000` |
| `MAIL_USERNAME`, `MAIL_PASSWORD` | для писем | Учётная запись SMTP (Gmail, SSL `smtp.gmail.com:465`) |
| `ADMIN_EMAIL` | нет | Email существующего пользователя, которому при старте выдаётся роль `admin` |
| `TELEGRAM_GROUP_SERVICE_URL`, `TELEGRAM_GROUP_SERVICE_TOKEN` | для групп | Сервис создания Telegram-групп; без него создание группы возвращает `503` |
| `TIMEPAD_TOKEN` | рекомендуется | Bearer-токен API Timepad; хранить только в окружении |
| `TIMEPAD_REQUEST_INTERVAL_SECONDS` | нет | Пауза между страницами, по умолчанию 1.1 с; нужна для соблюдения лимитов API |
| `LOG_LEVEL` | нет | Уровень логирования, по умолчанию `INFO` |
| `CORS_ALLOWED_ORIGINS` | нет | Разрешённые origin клиента: JSON-массив или список через запятую |

В Compose `DATABASE_URL` и `ALEMBIC_DATABASE_URL` переопределяются из
`POSTGRES_*`, поэтому в `deploy/.env` их можно не дублировать. Не запускайте
Compose с `AUTH_COOKIE_SECURE=true` по HTTP: браузер не отправит cookie и вход
не сработает.

## Локальный запуск без backend-контейнера

```bash
# 1. Только PostgreSQL
docker compose --env-file .env -f deploy/docker-compose.yml up -d postgres

# 2. Зависимости
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 3. В корневом .env замените host postgres на localhost
#    DATABASE_URL=postgresql+asyncpg://postgres:change-me@localhost:5432/concerts
#    ALEMBIC_DATABASE_URL=postgresql+psycopg2://postgres:change-me@localhost:5432/concerts

# 4. Миграции и запуск
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Для проверки без PostgreSQL можно запустить тесты, не требующие базы:

```bash
python -m pytest -q
```

## Диагностика

| Симптом | Причина | Действие |
| ------- | ------- | -------- |
| `ALEMBIC_DATABASE_URL is not set` | Alembic не получил URL | Добавьте переменную в `.env` или окружение контейнера |
| `Connection refused` к PostgreSQL | База не готова | Проверьте `docker compose ps` и healthcheck; backend ждёт `service_healthy` |
| `401` после входа | Cookie не отправляется | Для HTTP установите `AUTH_COOKIE_SECURE=false`; проверьте домен и `BASE_URL` |
| CORS-ошибка в браузере | Origin клиента не разрешён | Добавьте адрес в `CORS_ALLOWED_ORIGINS` и перезапустите backend |
| `401` / `403` от Timepad | Токен или ограничения доступа | Проверьте `TIMEPAD_TOKEN` и доступность API |
| `429` от Timepad | Превышен лимит запросов | Дождитесь повторной попытки, проверьте паузу `TIMEPAD_REQUEST_INTERVAL_SECONDS` |
| Письмо не приходит | Неверные `MAIL_*` | Проверьте логи backend и пароль приложения Gmail |
| Группа не создаётся | Недоступен сервис Telegram | Проверьте `TELEGRAM_GROUP_SERVICE_URL` и токен |

Логи:

```bash
docker compose logs -f backend
docker compose logs -f postgres
```

Подключение к базе:

```bash
docker compose exec postgres psql -U postgres -d concerts
```

## Обновление версии

```bash
cd deploy
docker compose pull postgres
docker compose up --build -d
```

При старте backend применит новые миграции. Перед обновлением рабочей среды
сделайте резервную копию:

```bash
docker compose exec -T postgres pg_dump -U postgres concerts > backup.sql
```

## Запуск конкретного выпущенного релиза

Релиз состоит из согласованных тегов backend и frontend. Для проверки версии
сначала переключите оба репозитория на один и тот же тег, затем запускайте их
по обычной инструкции выше:

```bash
# backend
git fetch --tags origin
git checkout v0.6.0
cd deploy
cp .env.example .env
docker compose up --build

# в отдельном каталоге frontend
git fetch --tags origin
git checkout v0.6.0
# далее — команда запуска из README frontend
```

Для другого релиза замените `v0.6.0` на `v0.2.0`, `v0.4.0`, `v0.8.0` или
`v1.0.0`. Не смешивайте тег backend одного релиза с тегом frontend другого.

## Замечания для рабочей среды

- Замените все значения из `.env.example`, особенно `POSTGRES_PASSWORD` и
  `JWT_SECRET_KEY`.
- Включите `AUTH_COOKIE_SECURE=true` только при работе по HTTPS.
- Compose не содержит reverse proxy и TLS-терминации; в рабочей среде их
  настраивают отдельно.
- Том `postgres_data` — единственное место хранения данных; резервное
  копирование и мониторинг свободного места обязательны.
