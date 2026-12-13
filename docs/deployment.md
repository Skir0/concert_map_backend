# Развёртывание

## Состав

| Файл | Назначение |
| ---- | ---------- |
| `Dockerfile` | Образ backend: Python 3.14, зависимости, миграции, Uvicorn |
| `deploy/docker-compose.yml` | PostgreSQL 16, backend, frontend и Telegram-бот |
| `deploy/.env.example` | Шаблон переменных окружения для Compose |
| `.dockerignore` | Исключает `.env`, тесты, документацию и `deploy/` из контекста сборки |
| [`concert_map_frontend/Dockerfile`](https://github.com/chupachupsy/concert_map_frontend/blob/main/Dockerfile) | Production-образ frontend на Nginx |
| [`concert_map_telegram_bot/Dockerfile`](https://github.com/chupachupsy/concert_map_telegram_bot/blob/main/Dockerfile) | Образ Telegram-бота на Python 3.12 |

Compose собирает frontend и Telegram-бота из соседних репозиториев.
Перед запуском три репозитория должны быть клонированы в общий каталог на одном
уровне.

## Требования

- Docker Engine 24+ с Docker Compose v2;
- свободные порты `8000` (backend), `8080` (frontend) и `5432` (PostgreSQL) или
  другие значения `BACKEND_PORT`/`FRONTEND_PORT`/`POSTGRES_PORT`;
- доступ к Timepad API и токен в `TIMEPAD_TOKEN`; базовый URL интеграции —
  `https://api.timepad.ru/v1`.

## Быстрый старт

```bash
mkdir concertmap
cd concertmap
git clone https://github.com/chupachupsy/concert_map_backend.git
git clone https://github.com/chupachupsy/concert_map_frontend.git
git clone https://github.com/chupachupsy/concert_map_telegram_bot.git
cd concert_map_backend
cd deploy
cp .env.example .env
# задайте секреты backend, параметры Telegram и VITE_YANDEX_MAPS_API_KEY
docker compose run --rm telegram_bot python scripts/authorize_telegram.py
docker compose up --build -d
```

Сервисы: frontend — <http://localhost:8080>, backend health —
<http://localhost:8000/api/health>, Swagger UI — <http://localhost:8000/docs>.
PostgreSQL доступен на `localhost:${POSTGRES_PORT:-5432}`.
Для HTTP оставьте `AUTH_COOKIE_SECURE=false`. API base URL для браузера задаётся
переменной `VITE_API_BASE_URL` и обычно равен `http://localhost:8000`.

Остановка:

```bash
docker compose down
```

`docker compose down` сохраняет named volume `postgres_data`, поэтому база
переживает остановку и пересоздание контейнера. Сессия Telethon хранится в
`telegram_session_data`. Удаление томов уничтожит данные PostgreSQL и авторизацию
бота:

```bash
docker compose down -v
```

## Сервисы

| Сервис | Образ | Порт | Данные |
| ------ | ----- | ---- | ------ |
| `postgres` | сборка из `deploy/postgres/Dockerfile` (`postgres:16` + обновления безопасности Debian, без `gosu`, работает от пользователя `postgres`) | `127.0.0.1:POSTGRES_PORT:5432` | том `postgres_data` |
| `backend` | сборка из `Dockerfile` | `BACKEND_PORT:8000` | без тома |
| `frontend` | сборка из `concert_map_frontend/Dockerfile` | `FRONTEND_PORT:80` | без тома |
| `telegram_bot` | сборка из `concert_map_telegram_bot/Dockerfile` | только внутренняя сеть, `8100` | том `telegram_session_data` |

Backend стартует только после healthcheck PostgreSQL. При старте выполняется
`alembic upgrade head`, затем запускается Uvicorn на `0.0.0.0:8000`.
Telegram-бот запускается после готовности backend и PostgreSQL. Его внутренний
HTTP-сервис доступен backend по `http://telegram_bot:8100`; токен
`TELEGRAM_GROUP_SERVICE_TOKEN` должен совпадать у бота и backend. Перед первым
запуском выполните команду авторизации Telethon из быстрого старта; сессия
сохраняется в отдельном Docker volume и повторно авторизовываться после обычного
перезапуска не нужно.

После применения миграций на чистой базе автоматически добавляются демо-данные
для разработки: события, группы, заявки, связь event-admin с событиями,
предложение события и записи опыта/синхронизации. Демо-аккаунты
(`admin@example.com`, `user@example.com`, `event-admin@example.com`) создаются
**без пароля** и войти в них нельзя (замечание SEC-01,
[`security/owasp-review.md`](security/owasp-review.md)).

Тестовые пользователи для автотестов доступа создаются только в тестовом
окружении: задайте в `deploy/.env` `SEED_TEST_USERS=true` и `TEST_PASSWORD`
(не короче 12 символов, в репозиторий не попадает). При старте контейнера
скрипт `scripts/seed_test_users.py` назначит пароль из `TEST_PASSWORD`:

| Email | Роль | Назначение |
| --- | --- | --- |
| `user@example.com` | `user` | студент А |
| `user-b@example.com` | `user` | студент Б |
| `event-admin@example.com` | `user`, `event-admin` | event-admin |
| `admin@example.com` | `admin` | администратор |

На стенде выпуска `SEED_TEST_USERS` не задаётся.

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
| `POSTGRES_PORT` | нет | Порт PostgreSQL на хосте, по умолчанию `5432`; публикуется только на `127.0.0.1` |
| `BACKEND_PORT` | нет | Порт backend на хосте, по умолчанию `8000` |
| `FRONTEND_PORT` | нет | Порт frontend на хосте, по умолчанию `8080` |
| `VITE_API_BASE_URL` | нет | URL API, доступный браузеру; по умолчанию `http://localhost:8000` |
| `VITE_YANDEX_MAPS_API_KEY` | для карт | Публичный ключ JavaScript API Яндекс.Карт |
| `VITE_GOOGLE_CLIENT_ID` | нет | Публичный client ID Google OAuth |
| `VITE_LOG_LEVEL` | нет | Уровень логов frontend при сборке, по умолчанию `info` |
| `DATABASE_URL` | да | asyncpg-подключение приложения |
| `ALEMBIC_DATABASE_URL` | да | psycopg2-подключение Alembic |
| `JWT_SECRET_KEY` | да | Секрет подписи JWT, не короче 32 символов |
| `SUPPORT_MESSAGE_ENCRYPTION_KEY` | рекомендуется | URL-safe base64 от случайных 32 байт; используйте отдельный ключ и храните резервную копию |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | нет | Срок жизни токена, по умолчанию `60` |
| `AUTH_COOKIE_SECURE` | нет | `true` — cookie только по HTTPS; для локального HTTP — `false` |
| `BASE_URL` | нет | Базовый адрес для ссылок в письмах, по умолчанию `http://localhost:8000` |
| `MAIL_USERNAME`, `MAIL_PASSWORD` | для писем | Учётная запись SMTP (Gmail, SSL `smtp.gmail.com:465`) |
| `ADMIN_EMAIL` | нет | Email существующего пользователя, которому при старте выдаётся роль `admin` |
| `ENABLE_API_DOCS` | нет | `true` открывает `/docs`, `/redoc`, `/openapi.json` и `/support-test`; по умолчанию `false`, на стенде выпуска не включать |
| `SEED_TEST_USERS`, `TEST_PASSWORD` | только тест | `true` создаёт тестовых пользователей с паролем `TEST_PASSWORD` (≥ 12 символов); на стенде выпуска не задаются |
| `TELEGRAM_GROUP_SERVICE_URL`, `TELEGRAM_GROUP_SERVICE_TOKEN` | для групп | Внутренний адрес Telegram-бота (`http://telegram_bot:8100`) и общий с ботом токен |
| `BOT_TOKEN`, `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `BOT_USERNAME` | да | Учётные данные бота и Telethon-пользователя |
| `TELEGRAM_ADMIN_IDS`, `TELEGRAM_MODERATION_TOKEN` | для модерации | Telegram ID администраторов и общий с ботом токен модерации |
| `TELEGRAM_USER_SESSION` | нет | Путь к файлу сессии; в контейнере хранится в томе `/data` |
| `SOCIAL_CHECK_INTERVAL_SECONDS`, `TELEGRAM_PROXY` | нет | Интервал проверки соцсетей и необязательный прокси Telegram API |
| `TIMEPAD_TOKEN` | рекомендуется | Bearer-токен API Timepad; хранить только в окружении |
| `TIMEPAD_REQUEST_INTERVAL_SECONDS` | нет | Пауза между страницами, по умолчанию 1.1 с; нужна для соблюдения лимитов API |
| `TIMEPAD_SYNC_INTERVAL_SECONDS` | нет | Интервал фоновой полной синхронизации, по умолчанию 28800 секунд (8 часов) |
| `LOG_LEVEL` | нет | Уровень логирования, по умолчанию `INFO` |
| `CORS_ALLOWED_ORIGINS` | нет | Разрешённые origin клиента: JSON-массив или список через запятую |

В Compose `DATABASE_URL` и `ALEMBIC_DATABASE_URL` переопределяются из
`POSTGRES_*`, поэтому в `deploy/.env` их можно не дублировать. Не запускайте
Compose с `AUTH_COOKIE_SECURE=true` по HTTP: браузер не отправит cookie и вход
не сработает.

После запуска backend фоновая задача сразу загружает полный каталог Timepad,
затем повторяет загрузку с интервалом `TIMEPAD_SYNC_INTERVAL_SECONDS`.
После успешного импорта события, завершившиеся более трёх календарных месяцев
назад, удаляются вместе со связанными группами и другими зависимыми записями.
Если Timepad недоступен, запуск фиксируется как неуспешный, а очистка не
выполняется; следующая попытка состоится по расписанию.

## Локальный запуск без backend-контейнера

```bash
# Подготовьте оба env-файла:
cp deploy/.env.example deploy/.env
cp deploy/.env.example .env
# В корневом .env замените host postgres на localhost в URL подключения
# И задайте TELEGRAM_GROUP_SERVICE_URL=http://localhost:8100 для backend на хосте

# Только PostgreSQL из Compose:
docker compose --env-file deploy/.env -f deploy/docker-compose.yml up -d postgres

# Зависимости и запуск backend на хосте:
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Миграции и запуск:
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
