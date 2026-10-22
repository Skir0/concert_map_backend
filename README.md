# ConcertMap Backend

Backend сервиса ConcertMap: предоставляет каталог концертных и других событий, получает события из KudaGo и сохраняет их в локальную базу данных для последующего чтения.

## Возможности

- Просмотр событий, полученных напрямую из KudaGo.
- Просмотр списка событий из локальной базы с фильтром по датам и постраничной выдачей.
- Запуск фоновой инкрементальной синхронизации KudaGo и получение статуса её выполнения.
- Хранение событий, групп участников, заявок пользователей и истории синхронизаций.

## Технологический стек

- Python, FastAPI, Uvicorn — HTTP API и ASGI-сервер.
- Pydantic — схемы и валидация данных.
- SQLAlchemy 2 (async) и asyncpg — асинхронная работа с PostgreSQL.
- Alembic — миграции схемы базы данных.
- PostgreSQL 16 — хранилище данных; Docker Compose используется для локального запуска БД.
- httpx — HTTP-клиент для интеграции с KudaGo.
- pytest, pytest-asyncio — тестирование.

## Запуск локально

1. Создайте виртуальное окружение и установите зависимости:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Создайте `.env` на основе `.env.example`. Задайте параметры PostgreSQL для Docker Compose и `DATABASE_URL` для приложения в формате SQLAlchemy async, например `postgresql+asyncpg://<user>:<password>@localhost:5432/<database>`.

3. Запустите PostgreSQL и примените миграции:

   ```bash
   docker compose up -d postgres
   alembic upgrade head
   ```

4. Запустите API:

   ```bash
   uvicorn app.main:app --reload
   ```

Сервер по умолчанию доступен по адресу `http://localhost:8000`. Интерактивная документация FastAPI: `/docs`, альтернативная документация: `/redoc`.

## Роли и варианты использования

Пользовательские операции создания групп и подачи заявок требуют cookie-аутентификации. Просмотр списка групп по событию доступен без входа, чтобы пользователь мог открыть ссылку-приглашение в Telegram.

| Роль / участник | Действия |
| --- | --- |
| Пользователь | Просматривает события, создает группу для концерта и открывает приглашение в Telegram, присоединяется к группе. |
| Администратор | Обрабатывает запросы на добавление событий и запускает синхронизацию с KudaGo. В текущем API доступна синхронизация; обработка запросов на добавление события пока не реализована. |
| KudaGo | Внешний источник событий, к которому backend обращается для чтения и синхронизации данных. |

Модели `users`, `groups` и `applications` отражают предметную область совместного посещения событий. Группы создаются через `POST /api/db/groups/`; для Telegram-группы backend хранит её chat ID и invite link. Внутренний сервис Telegram-бота использует авторизованный Telethon-аккаунт для создания группы; учётная запись сайта не получает права администратора Telegram.

### Диаграмма вариантов использования

![Диаграмма вариантов использования ConcertMap Backend](docs/images/use-cases.svg)

## Схема базы данных

ER-диаграмма отражает ORM-модели проекта. `events` связана с `groups` и `applications`; заявка принадлежит пользователю и событию, а группа в заявке необязательна. `sync_runs` хранит отдельные запуски импорта и не имеет внешних ключей к другим таблицам.

![ER-диаграмма ConcertMap Backend](docs/images/er-diagram.svg)

Кратко о таблицах:

- `events` — событие, включая ID события в KudaGo, время начала, место и координаты.
- `users` — профиль пользователя, идентифицированный внешним `BigInteger` ID.
- `groups` — группа для события, город отправления, параметры размещения и число участников.
- `applications` — связь пользователя с событием и, при наличии, группой; пара `event_id` + `user_id` уникальна.
- `sync_runs` — параметры, состояние, прогресс, счётчики и временные отметки запуска синхронизации.

## HTTP API

Маршруты личного кабинета и пользовательские операции с группами требуют cookie авторизации `users_access_token`, полученную через `POST /api/auth/login`. Параметры валидируются FastAPI; интерактивная спецификация OpenAPI доступна на `/docs`.

### Редактирование личного кабинета

Каждый PATCH-запрос изменяет одно поле текущего пользователя, определённого по cookie, и возвращает `200` с обновлённым профилем (`id`, `name`, `age`, `city`, `email`).

| Метод | Путь | JSON-тело |
| --- | --- | --- |
| `PATCH` | `/api/users/me/name` | `{"name": "Никита"}` |
| `PATCH` | `/api/users/me/age` | `{"age": 25}` |
| `PATCH` | `/api/users/me/city` | `{"city": "Минск"}` |
| `PATCH` | `/api/users/me/email` | `{"email": "nikita@example.com"}` |

Поле обязательно; `null` и дополнительные поля запрещены. Имя и город не могут быть пустыми; пробелы по краям удаляются. Возраст — целое число от `1` до `2147483647`. Email проверяется и приводится к нижнему регистру; после изменения вход выполняется по новому адресу, текущая сессия сохраняется. Ошибки: `401` — нет действующей авторизации, `422` — некорректные данные, `409` — email уже занят.

### Остальные маршруты

| Метод | Путь | Назначение |
| --- | --- | --- |
| `GET` | `/` | Информация о сервисе и его текущем статусе. |
| `GET` | `/health` | Проверка доступности приложения; возвращает `{"status":"ok"}`. |
| `GET` | `/api/kudago/events/` | Получить список событий напрямую из KudaGo. Query-параметры: `city` (необязательный код города), `page` (по умолчанию `1`, минимум `1`), `page_size` (по умолчанию `20`, диапазон `1–100`). Ответ — данные KudaGo. |
| `GET` | `/api/kudago/events/{event_id}` | Получить событие по ID KudaGo. Ответ — данные KudaGo. `404`, если событие не найдено; `503`, если KudaGo недоступен. |
| `GET` | `/api/db/events/` | Получить события из БД. Query-параметры: `limit` (по умолчанию `20`, диапазон `1–100`), `offset` (по умолчанию `0`), `starts_from` и `starts_to` (необязательные даты-времена ISO 8601). Ответ — массив событий, отсортированный по времени начала. |
| `GET` | `/api/db/events/upcoming` | Получить все события на ближайшие три месяца. Поддерживает `limit` (необязательный, до `10000`), `city`, `title`, `artist`, `place`, `starts_from` и `starts_to`. Если даты не переданы, backend использует диапазон от текущего момента до текущего момента плюс три календарных месяца. |
| `GET` | `/api/db/events/{event_id}` | Получить событие из БД по внутреннему ID. Ответ — объект события; `404`, если запись отсутствует. |
| `POST` | `/api/sync/kudago` | Поставить полную синхронизацию KudaGo в очередь. Если `city` не указан, загружаются все доступные события всех городов; `city` (необязательный, от 1 до 32 символов) оставляет режим одного города. Endpoint не принимает параметры страниц: размер внутренних запросов к KudaGo фиксирован worker-ом. Обрабатываются валидные события с датой проведения от момента запуска до трёх календарных месяцев вперёд. Возвращает `202 Accepted` с `sync_id`; если для scope уже есть активная синхронизация — `409 Conflict`. |
| `GET` | `/api/sync/kudago/{sync_id}` | Получить статус синхронизации: `id`, `city`, `scope`, `status`, `received`, `synced`, `inserted`, `updated`, `unchanged`, `skipped`, `current_page`, `error`, `created_at`, `started_at`, `finished_at`. Возвращает `404`, если запуск не найден. Для полной синхронизации `city` равен `null`, а `scope` — `all`. |

Объект события из БД содержит поля `id`, `kudago_id`, `artist_name`, `title`, `starts_at`, `place_name`, `city`, `latitude`, `longitude` и `event_url`. Поля, для которых KudaGo не передал значение, могут быть `null`.

Фильтры `city`, `title`, `artist` и `place` выполняются непосредственно в PostgreSQL через `ILIKE`. Для фильтрации города при полной синхронизации KudaGo должен передать `location`; при запуске синхронизации конкретного города значение запуска сохраняется в событии.

Ошибки интеграции и синхронизации отражаются HTTP-статусом и/или полем `error` в статусе запуска. Endpoint запускает одну полную фоновую загрузку всех найденных событий; техническая пагинация KudaGo скрыта внутри клиента и нужна только для получения полного ответа внешнего API. Существующие записи определяются по уникальному `kudago_id`: новые вставляются, изменившиеся обновляются, неизменившиеся пропускаются. Данные из БД не удаляются. В логах фиксируются постановка в очередь, scope, границы периода, количество полученных событий, счётчики и итог запуска.
# Creating concert Telegram groups

The authenticated `POST /api/db/groups/` endpoint provisions a Telegram group
for the event (using its artist, title, date, and venue from the database) and
stores its invite link. The backend talks to the Telegram bot's internal
`/internal/groups` endpoint; set `TELEGRAM_GROUP_SERVICE_URL` and
`TELEGRAM_GROUP_SERVICE_TOKEN` in the backend environment. Configure the bot
with the same token and set `TELEGRAM_GROUP_SERVICE_HOST` / `PORT` so the
backend can reach it. Apply the backend Alembic migrations before deployment.

`GET /api/db/groups/?event_id=<id>` returns provisioned groups with invite
links for the frontend. The website creator gets a membership record in the
backend database; no Telegram administrator privileges or Telegram membership
are assigned to that website account.
