# ConcertMap — серверная часть

Серверная часть ИС «ConcertMap»: каталог событий, группы совместного посещения,
заявки, профили пользователей, модерация пользовательских предложений и
синхронизация событий с Timepad.

**Стек:** Python 3.14, FastAPI, SQLAlchemy 2 (async), Alembic, PostgreSQL 16,
Docker Compose. Обоснование — в [ADR-0001](docs/adr/ADR-0001-technology-stack.md).

## Быстрый старт

Для production-запуска нужен Docker (Docker Desktop, OrbStack или Docker Engine
с Compose v2). Репозитории backend, frontend и Telegram-бота должны лежать рядом,
так как Compose собирает их образы.

```bash
mkdir concertmap
cd concertmap
git clone https://github.com/chupachupsy/concert_map_backend.git
git clone https://github.com/chupachupsy/concert_map_frontend.git
git clone https://github.com/chupachupsy/concert_map_telegram_bot.git
cd concert_map_backend/deploy
cp .env.example .env
# задайте секреты backend и Telegram-параметры в .env
docker compose run --rm telegram_bot python scripts/authorize_telegram.py
docker compose up --build -d
```

Для карт задайте `VITE_YANDEX_MAPS_API_KEY`. Для локального HTTP оставьте
`AUTH_COOKIE_SECURE=false`, иначе браузер не сохранит cookie входа. PostgreSQL
хранит данные в именованном томе `postgres_data`; обычные перезапуски контейнера
и `docker compose down` данные не удаляют. Telethon-сессия бота сохраняется
в `telegram_session_data`.

**Проверка:**

- frontend — <http://localhost:8080>;
- Swagger UI — <http://localhost:8000/docs>;
- состояние сервера — `curl http://localhost:8000/api/health` → `{"status":"ok"}`;
- корневой ответ — `curl http://localhost:8000/` → `{"service":"ConcertMap API","status":"running"}`.

Остановить: `docker compose down`. Не используйте `docker compose down -v`, если
нужно сохранить базу. Подробная инструкция, переменные окружения и типичные
проблемы — [`docs/deployment.md`](docs/deployment.md).

## Что реализовано

- События из локальной БД: список, фильтры по городу, датам, названию,
  исполнителю и месту, список городов со счётчиком, ближайшие события.
- Прокси к API Timepad и синхронизация событий в БД с журналом запусков
  (`sync_runs`), защитой от параллельных запусков и повторными попытками.
  Синхронизация только добавляет новые события с валидными координатами:
  изменённые и удалённые администраторами не перезаписываются и не
  возвращаются.
  Контракт интеграции и правила отказоустойчивости описаны в
  [ADR-0003](docs/adr/ADR-0003-timepad-api-integration.md).
- Полная синхронизация каталога Timepad сразу после старта и далее каждые
  8 часов по умолчанию; после успешной синхронизации удаляются события старше
  трёх календарных месяцев и связанные с ними группы.
- Переключение интерфейса между русским, белорусским и английским языками;
  выбранный язык хранится в браузере, а backend сохраняет cookie `lang`.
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
пытается определить их по площадке, адресу и городу. Backend выделяет улицу и
номер дома из адресной строки и использует ArcGIS World Geocoding API; в БД
принимаются только результаты уровня дома с достаточным score. URL и таймаут
провайдера настраиваются через `GEOCODING_URL` и
`GEOCODING_TIMEOUT_SECONDS`.

Заявки ожидают модерации в статусе `pending`. Сайт-администратор управляет ими
через `/api/admin/event-submissions`; Telegram-администраторы могут использовать
`/pending_events`. Для модерации задайте одинаковые
`TELEGRAM_MODERATION_TOKEN` и `TELEGRAM_ADMIN_IDS` в backend и боте.

## Структура репозитория

| Папка | Содержимое |
| --- | --- |
| `api/` | Контракт API [`openapi.yaml`](api/openapi.yaml) — договор между сервером и клиентом |
| `docs/security/` | [Проверка по OWASP](docs/security/README.md): отчёт, матрица доступа, результаты сканеров |
| `app/` | Исходный код: `api/`, `services/`, `models/`, `schemas/`, `core/`, `db/` |
| `deploy/` | `docker-compose.yml`, образец переменных окружения и запуск полного стека |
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

В корневом `.env` замените `postgres` на `localhost` в `DATABASE_URL` и
`ALEMBIC_DATABASE_URL`, а `TELEGRAM_GROUP_SERVICE_URL` задайте как
`http://localhost:8100`, если бот запущен на этой же машине. Для Compose
скопируйте env-файл также в `deploy/.env`, затем:

```bash
cp deploy/.env.example deploy/.env
docker compose --env-file deploy/.env -f deploy/docker-compose.yml up -d postgres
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

- [Аватары пользователей: API и хранение](docs/avatars.md)

- [Оглавление документации](docs/README.md)
- [Правила работы с репозиторием](CONTRIBUTING.md): ветки, коммиты, pull request, ревью
- [Контракт API](api/openapi.yaml) и Swagger UI на `/docs` (при `ENABLE_API_DOCS=true`)
- [Архитектура C4](docs/c4/README.md), [ADR-0002](docs/adr/ADR-0002-modular-monolith.md)
- [Интеграция Timepad](docs/adr/ADR-0003-timepad-api-integration.md) и
  [операционный переход](docs/timepad-transition.md)
- [Схема БД](docs/uml/schema.svg) и [описание БД](docs/database.md)
- [Развёртывание](docs/deployment.md)

### Docker-образы

- [Backend Dockerfile](Dockerfile)
- [Frontend Dockerfile](https://github.com/chupachupsy/concert_map_frontend/blob/main/Dockerfile)
  (frontend нужно клонировать рядом с backend)
- [Telegram bot Dockerfile](https://github.com/chupachupsy/concert_map_telegram_bot/blob/main/Dockerfile)
- База использует официальный образ [`postgres:16`](https://github.com/docker-library/postgres/blob/master/16/bookworm/Dockerfile);
  отдельный Dockerfile проекта не нужен, данные хранятся в Docker volume.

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

## Разработка базового функционала приложения **backend**

### 1. Управление доступом по ролям

В приложении реализован RBAC с тремя ролями:

| Роль | Возможности |
| --- | --- |
| `user` | регистрация и вход, просмотр событий и новостей, профиль, заявки на события, создание и вступление в группы, собственный чат поддержки |
| `event-admin` | просмотр и редактирование только закреплённых событий, а также CRUD новостей этих событий |
| `admin` | все возможности `event-admin`, управление всеми событиями и новостями, пользователями, группами, заявками на модерацию и чатами поддержки |

Текущий пользователь извлекается из HttpOnly-cookie и проверяется в
[`app/core/dependencies.py`](app/core/dependencies.py). Там же находятся
зависимости `require_any_role`, `require_permission` и проверка
объектной области `user_can_manage_event`. Для `event-admin` область доступа
хранится в связующей таблице `event_admin_events`; `admin` имеет глобальный
доступ. Модель RBAC и журнал аудита находятся в
[`app/models/rbac.py`](app/models/rbac.py), связи пользователя с ролями — в
[`app/models/user.py`](app/models/user.py).

Применение ограничений в API:

- административный роутер защищён `Depends(require_role("admin"))` —
  [`app/api/admin.py`](app/api/admin.py);
- операции event-admin защищены `require_any_role("event-admin", "admin")`
  и дополнительной проверкой закрепления события —
  [`app/api/event_admin.py`](app/api/event_admin.py);
- чат поддержки разделён на пользовательские и административные операции —
  [`app/api/support.py`](app/api/support.py);
- бизнес-проверки доступа к событию и аудит изменений выполняются в сервисах:
  [`app/services/event_admin.py`](app/services/event_admin.py),
  [`app/services/news.py`](app/services/news.py),
  [`app/services/support.py`](app/services/support.py).

### 2. Backend: сущности, CRUD, выборки и тесты

API сгруппировано по ролям следующим образом.

**Гость:**

- `POST /api/auth/register`, `GET /api/auth/verify-email`;
- `GET /api/events`, `/api/events/upcoming`, `/api/events/cities`,
  `/api/events/{event_id}` — выборки событий с фильтрами по городу, датам,
  названию, исполнителю и месту, пагинация и список городов со счётчиками;
- `GET /api/events/{event_id}/news` и `GET /api/db/events/{event_id}/posts`;
- `GET /api/health`.

**Авторизованный пользователь (`user`):**

- `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout`;
- `/api/users/me` — профиль, заявки, мои события, группы и персональная лента
  новостей;
- `/api/groups` — создание группы, список групп события и вступление;
- `/api/users/me/event-submissions` — создание и просмотр собственных
  предложений событий;
- `/api/news/global`, `/api/support` и WebSocket `/ws/support`.

**Администратор (`admin`):**

- `/api/admin/users`, `/api/admin/users/{user_id}`, `/api/admin/users/{user_id}/roles`,
  `/api/admin/groups`, `/api/admin/applications` — выборки, смена роли и
  административные обновления групп и заявок;
- `/api/admin/news` — CRUD глобальных и событийных новостей;
- `/api/admin/event-submissions` — список, одобрение и отклонение предложений;
- `/api/support/admin` — список чатов, назначение администратора и изменение
  статуса;
- `/api/sync/timepad` и `/api/sync/timepad/{city}` — запуск синхронизации и
  получение статуса.

**Администратор события (`event-admin`) и `admin`:**

- `/api/event-admin/events` — список доступных событий;
- `/api/event-admin/events/{event_id}` — изменение и удаление события;
- `/api/event-admin/events/{event_id}/news` — CRUD новостей в пределах
  закреплённого события.

Сводный контракт доступен в [OpenAPI](api/openapi.yaml), интерактивная
документация — на `/docs`.

Основные сервисы: [`app/services/events.py`](app/services/events.py),
[`app/services/groups.py`](app/services/groups.py),
[`app/services/news.py`](app/services/news.py),
[`app/services/event_submission.py`](app/services/event_submission.py),
[`app/services/auth.py`](app/services/auth.py),
[`app/services/support.py`](app/services/support.py),
[`app/services/event_sync.py`](app/services/event_sync.py).

В проекте реализована вертикаль `Controller → Service → Validation →
DAO/Repository → Entity` для следующих предметных сущностей:

| Сущность | Controller/API | Service | Validation/DTO | DAO/Repository и Entity |
| --- | --- | --- | --- | --- |
| `User` | `app/api/auth.py`, `app/api/users.py`, `app/api/admin.py` | `app/services/auth.py`, `app/services/account_changes.py` | `app/schemas/auth.py`, `app/schemas/user.py`, `app/schemas/account_changes.py` | SQLAlchemy-запросы сервисов; `app/models/user.py` |
| `Event` | `app/api/events.py`, `app/api/db_events.py`, `app/api/event_admin.py` | `app/services/events.py`, `app/services/event_admin.py` | `app/schemas/db_event.py`, `app/schemas/admin.py` | SQLAlchemy-запросы сервисов; `app/models/event.py` |
| `Group` и `Application` | `app/api/groups.py`, `app/api/admin.py` | `app/services/groups.py` | `app/schemas/group.py`, `app/schemas/admin.py` | SQLAlchemy-запросы сервисов; `app/models/group.py`, `app/models/application.py` |
| `News` | `app/api/news.py`, `app/api/admin.py`, `app/api/event_admin.py` | `app/services/news.py` | `app/schemas/news.py` | SQLAlchemy-запросы сервиса; `app/models/news.py` |
| `EventSubmission` | `app/api/users.py`, `app/api/admin.py`, `app/api/telegram_moderation.py` | `app/services/event_submission.py` | `app/schemas/event_submission.py` | SQLAlchemy-запросы сервиса; `app/models/event_submission.py` |
| `SupportChat` и `SupportMessage` | `app/api/support.py`, `app/api/support_ws.py` | `app/services/support.py` | `app/schemas/support.py` | SQLAlchemy-запросы сервиса; `app/models/support.py` |
| `SyncRun` | `app/api/sync.py` | `app/services/sync_worker.py`, `app/services/event_sync.py` | `app/schemas/timepad_event.py` | SQLAlchemy-запросы сервисов; `app/models/sync_run.py` |

В текущей архитектуре отдельные классы Repository не выделялись: роль DAO/
Repository выполняют типизированные запросы SQLAlchemy внутри сервисного слоя
через `AsyncSession`. Это зафиксировано в структуре модульного монолита и не
меняет границ API или тестируемость сервисов.

Модульные и интеграционные тесты сервисов и API:

- [`tests/test_services.py`](tests/test_services.py) — группы, события,
  синхронизация, интеграции и обработка ошибок;
- [`tests/test_auth_service.py`](tests/test_auth_service.py) — сервис
  аутентификации;
- [`tests/test_event_filters.py`](tests/test_event_filters.py) — фильтры,
  пагинация и сложные выборки событий;
- [`tests/test_rbac_access.py`](tests/test_rbac_access.py) — проверки ролей,
  `401/403`, глобального и объектного доступа;
- [`tests/test_event_admin.py`](tests/test_event_admin.py),
  [`tests/test_news_admin.py`](tests/test_news_admin.py) — CRUD event-admin и
  admin;
- [`tests/test_groups.py`](tests/test_groups.py),
  [`tests/test_news.py`](tests/test_news.py),
  [`tests/test_support.py`](tests/test_support.py),
  [`tests/test_event_submission_flow.py`](tests/moderation/test_event_submission_flow.py).

### 3. Клиентская часть и дизайн

Backend предоставляет клиенту Swagger/OpenAPI-контракт, DTO с единым форматом
ответов и параметрами фильтрации, а также статические страницы проверки
аккаунта и поддержки: [`app/static`](app/static). Пользовательский интерфейс
должен скрывать действия, недоступные роли, но окончательная проверка всегда
выполняется backend и возвращает `401` или `403`. Для экранов предусмотрены
следующие сценарии: каталог событий с фильтрами и картой, карточка события с
новостями, профиль пользователя, группы совместного посещения, модерация и
административная панель.

Архитектурные и UML-материалы: [C4](docs/c4/README.md),
[диаграмма вариантов использования](docs/uml/use-cases.svg),
[ER-диаграмма](docs/uml/er-diagram.svg), [схема БД](docs/uml/schema.svg).

## Полнотекстовый поиск

`GET /api/search` — публичный поиск по событиям и новостям из локальной БД.
У событий ищутся название, исполнитель, место и город; у новостей — заголовок
(отдельного текста новости в модели нет). Личные данные и сообщения поддержки
в поиск не входят. Перед использованием выполните `alembic upgrade head`.

| Параметр | Назначение |
| --- | --- |
| `q` | Текст поиска, 1–500 символов. Без него работают только фильтры |
| `type` | `event` или `news`; без параметра — оба типа |
| `city` | Город события, точное совпадение без учёта регистра |
| `artist`, `place` | Часть имени исполнителя / названия места без учёта регистра |
| `date_from`, `date_to` | Включительные границы даты события / публикации новости, ISO 8601; без часового пояса — UTC |
| `author_id` | ID администратора, создавшего новость; события при этом исключаются |
| `sort` | `relevance` (по умолчанию), `date`, `title` |
| `order` | `desc` (по умолчанию) или `asc` |
| `limit`, `offset` | Размер страницы (1–100, по умолчанию 20) и смещение (от 0) |

Все фильтры применяются одновременно. Для новостей город, исполнитель и место
берутся из связанного события; глобальные новости при этих фильтрах исключаются.
Новости без даты исключаются при фильтрации дат и идут последними при сортировке
по дате. Категории событий в текущей модели нет, фильтр категории не предусмотрен.

Поиск использует PostgreSQL `tsvector`, `plainto_tsquery` и русскую языковую
конфигурацию: учитывает формы слов и требует совпадения всех значимых слов
запроса. Это поиск слов, без исправления опечаток или поиска произвольных частей
слов. Запрос только из знаков пунктуации или стоп-слов даёт пустой результат.
Релевантность вычисляется через `ts_rank`; без `q` равна нулю.
При одинаковом значении сортировки порядок определяется типом и ID.

Пример: `GET /api/search?q=джазовый%20оркестр&city=Минск&type=event&sort=date&order=asc`.

```json
{
  "items": [
    {
      "type": "event", "id": 1, "title": "Концерт джазового оркестра",
      "date": "2026-12-10T18:00:00Z", "event_id": 1,
      "city": "Минск", "artist_name": "Квартет", "place_name": "Филармония",
      "author_id": null, "url": null, "relevance": 0.1
    }
  ],
  "total": 1, "limit": 20, "offset": 0
}
```

`total` — число совпадений до пагинации. У новости `event_id` может быть `null`.
Без совпадений API возвращает HTTP 200 и `items: [], total: 0`; при смещении
за последнюю страницу список пустой, но `total` сохраняется. Пустые строки,
недопустимые параметры и обратный диапазон дат возвращают HTTP 422.

### 4. Администрирование ролей и realtime-уведомления

Администратор может заменить единственную роль пользователя через
`PATCH /api/admin/users/{user_id}/roles`. Допустимые роли: `user`, `event-admin`
и `admin`; результат и предыдущее состояние записываются в аудит-журнал.
Изменение роли выполняется только в рамках транзакции.

Реaltime-доставка разделена на два WebSocket endpoint:

- `/ws/support` — поддержка чатов, сообщения, статус и позиции чтения;
- `/ws/notifications` — cookie-аутентифицированные уведомления о глобальных
  новостях.

Актуальное состояние остаётся доступно через REST API. История поддержки и
продвижение маркера чтения сохраняются в PostgreSQL.
