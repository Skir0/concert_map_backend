# ConcertMap — серверная часть

Серверная часть ИС «ConcertMap»: каталог событий, группы совместного посещения,
заявки, профили пользователей, модерация пользовательских предложений и
синхронизация событий с Timepad.

**Стек:** Python 3.14, FastAPI, SQLAlchemy 2 (async), Alembic, PostgreSQL 16,
Docker Compose. Обоснование — в [ADR-0001](docs/adr/ADR-0001-technology-stack.md).

## Быстрый старт

Нужен только Docker (Docker Desktop, OrbStack или Docker Engine с Compose v2).
Docker должен быть запущен.

```bash
git clone https://github.com/Skir0/concert_map_backend.git
cd concert_map_backend/deploy
cp .env.example .env
docker compose up --build
```

Перед первым запуском задайте в `deploy/.env` свои `POSTGRES_PASSWORD` и
`JWT_SECRET_KEY`. Для локального HTTP оставьте `AUTH_COOKIE_SECURE=false`, иначе
браузер не сохранит cookie входа.

**Проверка:**

- Swagger UI — <http://localhost:8000/docs>;
- состояние сервера — `curl http://localhost:8000/api/health` → `{"status":"ok"}`;
- корневой ответ — `curl http://localhost:8000/` → `{"service":"ConcertMap API","status":"running"}`.

Остановить: `Ctrl+C`, затем `docker compose down`. Подробная инструкция,
переменные окружения и типичные проблемы — [`docs/deployment.md`](docs/deployment.md).

## Что реализовано

- События из локальной БД: список, фильтры по городу, датам, названию,
  исполнителю и месту, список городов со счётчиком, ближайшие события.
- Прокси к API Timepad и синхронизация событий в БД с журналом запусков
  (`sync_runs`), защитой от параллельных запусков и повторными попытками.
  Контракт интеграции и правила отказоустойчивости описаны в
  [ADR-0003](docs/adr/ADR-0003-timepad-api-integration.md).
- Регистрация с подтверждением email, вход по HttpOnly-cookie, профиль,
  смена email и пароля.
- Группы совместного посещения: создание, вступление, список; при создании
  группы вызывается внешний сервис Telegram-бота. `GET
  /api/db/groups/{group_id}/telegram-info` получает через бота актуальные
  название, username, ссылку и число участников группы в Telegram.
- Заявки пользователя на события, списки «мои события» и «мои группы».
- Новости событий: публичный список, персональная лента по заявкам пользователя
  и фильтр ленты по событию. Публикации из соцсетей сохраняются в ту же таблицу
  `news`; `GET /api/db/events/{event_id}/posts` отдаёт её записи с платформой и
  датой публикации.
- Предложения событий на модерацию, одобрение/отклонение администратором,
  начисление опыта за одобренное событие.
- Роли `user`, `admin`, `event-admin`; `admin` и event-admin управляют
  закреплёнными событиями и новостями, а event-admin только в рамках
  `event_admin_events`; действия пишутся в журнал аудита.
- Проверка доступности `/health` и `/api/health`.

### Предложения событий и выбор места

Авторизованный пользователь отправляет предложение через
`POST /api/users/me/event-submissions`. Место можно выбрать из результатов
поиска `GET /api/geocoding/search?query=...` или указать координаты вручную.
`latitude` и `longitude` передаются только парой; если координат нет, backend
пытается определить их по площадке, адресу и городу. Поиск по умолчанию
использует Nominatim OpenStreetMap; URL, таймаут и email для провайдера
настраиваются через `GEOCODING_URL`, `GEOCODING_TIMEOUT_SECONDS` и
`GEOCODING_EMAIL`.

Заявки ожидают модерации в статусе `pending`. Сайт-администратор управляет ими
через `/api/admin/event-submissions`; Telegram-администраторы могут использовать
`/pending_events`. Для модерации задайте одинаковые
`TELEGRAM_MODERATION_TOKEN` и `TELEGRAM_ADMIN_IDS` в backend и боте.

## Структура репозитория

| Папка | Содержимое |
| --- | --- |
| `api/` | Контракт API [`openapi.yaml`](api/openapi.yaml) — договор между сервером и клиентом |
| `app/` | Исходный код: `api/`, `services/`, `models/`, `schemas/`, `core/`, `db/` |
| `deploy/` | `docker-compose.yml`, образец переменных окружения и сборка образа |
| `docs/` | Документация проекта — [оглавление](docs/README.md) |
| `migrations/` | Миграции Alembic — источник истины для схемы БД |
| `sql/create_tables` | Ручной справочный скрипт схемы; не заменяет миграции |
| `tests/` | Модульные и интеграционные тесты |

## Разработка без Docker

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp deploy/.env.example .env
```

В `.env` замените `postgres` на `localhost` в `DATABASE_URL` и
`ALEMBIC_DATABASE_URL`, затем:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml up -d postgres
alembic upgrade head
uvicorn app.main:app --reload
```

Проверки перед изменением:

```bash
python -m compileall -q app
python -m pytest -q
```

Интеграционные тесты требуют `TEST_DATABASE_URL`; без неё PostgreSQL-тесты
пропускаются. Подробности — в [`docs/database.md`](docs/database.md).

## Документация

- [Оглавление документации](docs/README.md)
- [Правила работы с репозиторием](CONTRIBUTING.md): ветки, коммиты, pull request, ревью
- [Контракт API](api/openapi.yaml) и Swagger UI на `/docs`
- [Архитектура C4](docs/c4/README.md), [ADR-0002](docs/adr/ADR-0002-modular-monolith.md)
- [Интеграция Timepad](docs/adr/ADR-0003-timepad-api-integration.md) и
  [операционный переход](docs/timepad-transition.md)
- [Схема БД](docs/uml/schema.svg) и [описание БД](docs/database.md)
- [Развёртывание](docs/deployment.md)

### Чат поддержки

REST API чата доступен под `/api/support`, администраторские методы — под
`/api/support/admin`. Для realtime-обмена используется WebSocket
`/ws/support`; поддерживаются подключение к чату, отправка сообщений,
уведомления о новых сообщениях и синхронизация после переподключения. Нужна
авторизация через HttpOnly-cookie `users_access_token`. Подробности —
[`docs/support.md`](docs/support.md).

### Новости и доступ

Публичные новости события доступны через `GET /api/events/{event_id}/news`.
Авторизованный пользователь получает новости событий, на которые у него есть
заявка, через `GET /api/users/me/news?skip=0&limit=50`; результат отсортирован
от новых к старым. Управление выполняется через `POST`, `PATCH` и `DELETE`
на `/api/event-admin/events/{event_id}/news`. Эти операции доступны ролям
`admin` и `event-admin`; последний должен быть закреплён за событием.
Поля создания: обязательный `title` и опциональный HTTP(S) `url`.

## Команда

| Участник | Роль |
| --- | --- |
| Смычёк Кирилл (`Skir0`) | Team lead, backend, техническая документация |
| Абрамчик Никита | Backend, тестирование |
| Королюк Алексей | Frontend, UI |
| Филиппов Иван | Frontend, DevOps |

Переход и очистка тестовой БД: [инструкция Timepad](docs/timepad-transition.md).
