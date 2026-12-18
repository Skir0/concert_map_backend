# База данных

СУБД — **PostgreSQL 16** (`deploy/docker-compose.yml`). Приложение работает
через асинхронный драйвер `asyncpg`, миграции Alembic — через синхронный
`psycopg2`.

## Подключение

| Переменная | Назначение | Пример |
| ---------- | ---------- | ------ |
| `DATABASE_URL` | Подключение приложения (asyncpg) | `postgresql+asyncpg://postgres:change-me@postgres:5432/concerts` |
| `ALEMBIC_DATABASE_URL` | Подключение Alembic (psycopg2) | `postgresql+psycopg2://postgres:change-me@postgres:5432/concerts` |

- `app/db/database.py` загружает `.env`, создаёт async-движок и
  `async_sessionmaker`; сессия выдаётся зависимостью `get_db`.
- `migrations/env.py` читает `ALEMBIC_DATABASE_URL` и **без неё завершается
  ошибкой**. Один `DATABASE_URL` для Alembic недостаточен: драйвер `asyncpg`
  не подходит для синхронного движка Alembic.
- В Docker Compose оба URL формируются из `POSTGRES_*`, поэтому менять их в
  `deploy/.env` не нужно. При локальном запуске замените хост `postgres` на
  `localhost`.

## Миграции

Источник истины для схемы — [`migrations/`](../migrations), а не
[`sql/create_tables`](../sql/create_tables). Ручной SQL-файл оставлен как
справочник и может отставать от миграций.

```bash
# применить все миграции
alembic upgrade head

# создать новую миграцию после изменения моделей
alembic revision --autogenerate -m "add event index"

# откатить последнюю
alembic downgrade -1
```

В Docker-образе миграции применяются автоматически перед запуском Uvicorn:

```text
alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Перед выпуском проверьте, что миграции применяются на чистой базе
(`docker compose down -v && docker compose up --build`).

## Таблицы

| Таблица | Назначение | Ключевые ограничения |
| ------- | ---------- | -------------------- |
| `users` | Профиль, email, хеш пароля, подтверждение email, версия сессии, опыт | `email` уникален (может быть `NULL`); `id` — integer |
| `events` | События из Timepad и одобренные предложения пользователей | `timepad_id` уникален; индекс `(starts_at, id)`; индекс по `lower(btrim(city))` |
| `groups` | Группы совместного посещения события | `event_id` → `events.id`; счётчик участников и вместимость |
| `applications` | Заявка пользователя на событие и его группа | `UNIQUE (event_id, user_id)`; `user_id` → `users.id`; `group_id` → `groups.id` |
| `sync_runs` | Журнал запусков синхронизации Timepad | Частичный уникальный индекс: не более одного запуска в статусе `queued` или `running` |
| `excluded_timepad_events` | События Timepad, удалённые администратором | `timepad_id` — первичный ключ; `deleted_at` |
| `event_submissions` | Предложения событий на модерацию | `status` — `pending`/`approved`/`rejected` (значения задаёт Enum приложения; на уровне БД CHECK не создаётся); `user_id`, `reviewed_by_admin_id`, `duplicate_of_event_id` — внешние ключи |
| `user_experience_logs` | История начисления опыта | `user_id` → `users.id`; `delta` и `reason` обязательны |
| `roles` | Роли `user`, `admin`, `event-admin` | `name` уникален |
| `permissions` | Права `users:read`, `groups:read`, `groups:manage` | `code` уникален |
| `user_roles` | Связь пользователей и ролей | Составной первичный ключ |
| `role_permissions` | Связь ролей и прав | Составной первичный ключ |
| `admin_audit_logs` | Журнал административных изменений | `actor_user_id` → `users.id`; `before`/`after` — JSON |
| `event_admin_events` | Закрепление событий за event-admin | Составной первичный ключ; индекс по `event_id` |
| `news` | Новости, привязанные к событиям | `title` обязателен; `event_id` → `events.id` с `ON DELETE CASCADE`; `event_admin_id` → `users.id` с `ON DELETE SET NULL`; `url` опционален; индексы по `event_id` и `event_admin_id` |
| `support_chats` | Чаты техподдержки и назначение администратора | Уникальный активный чат на пользователя; статусы `open`, `in_progress`, `waiting_user`, `waiting_admin`, `closed` |
| `support_messages` | Сообщения чатов в зашифрованном виде | Составное ограничение `(chat_id, sender_id, client_message_id)`; текст хранится в `ciphertext` |
| `support_chat_reads` | Последняя прочитанная позиция каждого пользователя в чате | Составной первичный ключ `(chat_id, user_id)`; каскадное удаление с чатом и пользователем |

Полная ER-диаграмма — [`uml/schema.svg`](uml/schema.svg), исходник —
[`uml/schema.puml`](uml/schema.puml).

### Таблица `news`

| Поле | Тип | NULL | Назначение |
| ---- | --- | :--: | ---------- |
| `id` | integer | нет | Первичный ключ |
| `title` | text | нет | Заголовок; API ограничивает длину 255 символами |
| `event_id` | integer | нет | Событие; удаление события удаляет новости |
| `event_admin_id` | integer | да | Автор; при удалении пользователя становится `NULL` |
| `url` | text | да | Внешняя HTTP/HTTPS-ссылка |

Модель и миграция: `app/models/news.py` и
`migrations/versions/2b3c4d5e6f7a_add_news.py`. Личная лента строится по
`applications` текущего пользователя и сортируется от новых к старым.
Создание, изменение и удаление разрешены только `admin` либо event-admin,
закреплённому за событием через `event_admin_events`.

### Особенности данных

- `users.virify` — историческое имя флага подтверждения email; в коде
  используется как есть.
- `events.timepad_id` уникален. При одобрении пользовательского предложения
  создаётся событие с `timepad_id = -submission.id`; положительные ID
  зарезервированы для Timepad.
- `applications` уникальна по паре «событие + пользователь», поэтому один
  пользователь не может иметь две заявки на одно событие.
- `sync_runs` не даёт запустить вторую синхронизацию (любого города), пока
  предыдущая в статусе `queued` или `running`. Прерванные запуски помечаются
  `failed` при старте приложения.
- `events.source_address` — адрес, который прислал Timepad, после декодирования
  HTML-сущностей и удаления тегов; `events.place_name` — адрес в едином формате
  для клиента.
- Внешний текст (название, исполнитель и адрес события, заголовок новости)
  сохраняется очищенным от HTML-сущностей (`&quot;`, `&amp;`) и тегов
  (`app/core/text.py`). Миграция `j1a2b3c4d5e6` очистила ранее сохранённые строки;
  вернуть исходные сущности нельзя, поэтому откат ничего не меняет.
- Эндпоинт `GET /api/db/events/{event_id}/posts` читает таблицы `social_posts`
  и `artist_social_sources`. В миграциях этих таблиц нет, поэтому эндпоинт
  требует отдельной миграции до использования в рабочей среде.

## Роли и права

Миграция RBAC создаёт роли `user`, `admin`, `event-admin` и права
`users:read`, `groups:read`, `groups:manage`. Роль `admin` получает все три
права; роль `user` назначается при регистрации; `event-admin` дополнительно
закрепляется за конкретными событиями через `event_admin_events`.

Проверка прав — в [`app/core/dependencies.py`](../app/core/dependencies.py):
`get_current_user`, `require_any_role`, `require_permission`,
`user_can_manage_event`.

## Тестовая база

Интеграционные тесты создают временную схему в PostgreSQL и удаляют её после
завершения. Для запуска:

```bash
TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/concerts \
  python -m pytest -q
```

Без `TEST_DATABASE_URL` эти тесты пропускаются. Тесты модерации используют
SQLite (`aiosqlite`) и не требуют PostgreSQL.

### Полнотекстовые индексы

Миграция `91f2a3b4c5d6` добавляет в `events` и `news` столбцы
`search_vector` типа `tsvector`, вычисляемые PostgreSQL (`GENERATED ALWAYS AS … STORED`),
и индексы GIN `ix_events_search_vector`, `ix_news_search_vector`.
Вектор события включает title, artist_name, place_name, city; вектор новости — title.
Используется конфигурация `russian`. Существующие строки заполняются при миграции,
последующие вставки и изменения автоматически обновляют векторы и индексы.
Эти служебные столбцы управляются миграцией, не загружаются ORM-моделями и не
передаются в DTO. Автогенерация Alembic исключает их из кандидатов на удаление.
Откат миграции удаляет только поисковые индексы и столбцы, сохраняя исходные данные.
