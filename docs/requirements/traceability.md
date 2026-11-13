# Трассируемость возможностей

Документ связывает пользовательские возможности с HTTP-контрактом, кодом и
тестами. Идентификаторы требований (`US-…`, `FR-…`) ведутся в продуктовом
бэклоге; здесь они не дублируются, чтобы не создавать вторую версию истины.

## Функциональные возможности

| Возможность | HTTP | Код | Тесты |
| ----------- | ---- | --- | ----- |
| Регистрация, подтверждение email, вход, выход, текущий пользователь | `POST /api/auth/register`, `GET /api/auth/verify-email`, `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout` | `app/api/auth.py`, `app/services/auth.py`, `app/services/email_verification.py` | `tests/test_auth.py`, `tests/test_auth_service.py`, `tests/test_email_verification.py` |
| Смена email и пароля с подтверждением по почте | `POST /api/auth/change-email/request`, `POST /api/auth/change-email/confirm`, `POST /api/auth/change-password/request`, `POST /api/auth/change-password/confirm` | `app/api/account_changes.py`, `app/services/account_changes.py` | `tests/test_account_changes.py` |
| Просмотр событий, ближайших событий, городов, карточки события и новостей события | `GET /api/events`, `GET /api/events/upcoming`, `GET /api/events/cities`, `GET /api/events/{event_id}`, `GET /api/events/{event_id}/news` | `app/api/events.py`, `app/services/events.py` | `tests/test_event_filters.py`, `tests/test_event_dates.py`, `tests/test_city_extraction.py`, `tests/test_event_news.py` |
| Прокси-доступ к событиям KudaGo | `GET /api/kudago/events/`, `GET /api/kudago/events/{event_id}` | `app/api/kudago_events.py`, `app/services/kudago.py` | `tests/test_kudago_endpoints.py`, `tests/test_kudago_service.py` |
| Синхронизация событий KudaGo и журнал запусков | `POST /api/sync/kudago`, `POST /api/sync/kudago/{city}`, `GET /api/sync/kudago/{sync_id}` | `app/api/sync.py`, `app/services/event_sync.py`, `app/services/sync_worker.py`, `app/services/kudago.py` | `tests/test_sync_and_events.py`, `tests/test_sync_window.py`, `tests/test_sync_worker.py`, `tests/test_services.py` |
| Просмотр событий из локальной базы и фильтры по названию, исполнителю, месту | `GET /api/db/events/`, `GET /api/db/events/{event_id}` | `app/api/db_events.py`, `app/services/events.py` | `tests/test_event_filters.py`, `tests/test_sync_and_events.py` |
| Создание группы, список групп, вступление в группу | `POST /api/db/groups/`, `GET /api/db/groups/`, `POST /api/db/groups/{group_id}/applications` | `app/api/groups.py`, `app/services/groups.py`, `app/services/telegram_groups.py` | `tests/test_groups.py`, `tests/test_telegram_groups.py` |
| Профиль и личные списки пользователя | `GET /api/users/me/events`, `GET /api/users/me/groups`, `GET /api/users/me/news`, `PATCH /api/users/me/name`, `PATCH /api/users/me/age`, `PATCH /api/users/me/city` | `app/api/users.py`, `app/services/groups.py` | `tests/test_profile.py`, `tests/test_profile_lists.py` |
| Предложение события на модерацию и просмотр своих предложений | `POST /api/users/me/event-submissions`, `GET /api/users/me/event-submissions`, `GET /api/users/me/event-submissions/{submission_id}` | `app/api/users.py`, `app/services/event_submission.py` | `tests/moderation/test_event_submission_flow.py` |
| Модерация предложений: очередь, одобрение, отклонение | `GET /api/admin/event-submissions`, `GET /api/admin/event-submissions/{submission_id}`, `PATCH /api/admin/event-submissions/{submission_id}/approve`, `PATCH /api/admin/event-submissions/{submission_id}/reject` | `app/api/admin.py`, `app/services/event_submission.py` | `tests/moderation/test_event_submission_flow.py`, `tests/test_rbac_access.py` |
| Управление пользователями, группами и заявками администратором | `GET /api/admin/users`, `GET /api/admin/users/{user_id}`, `DELETE /api/users/{user_id}`, `GET /api/admin/groups`, `GET /api/admin/groups/{group_id}`, `PATCH /api/admin/groups/{group_id}`, `PATCH /api/admin/applications/{application_id}` | `app/api/admin.py`, `app/api/users.py` | `tests/test_users_api.py`, `tests/test_rbac_access.py` |
| Event-admin: закреплённые события | `GET /api/event-admin/events`, `PATCH /api/event-admin/events/{event_id}`, `DELETE /api/event-admin/events/{event_id}` | `app/api/event_admin.py`, `app/services/event_admin.py`, `app/core/dependencies.py` | `tests/test_event_admin.py`, `tests/test_rbac_access.py` |
| Event-admin/admin: управление новостями доступных событий | `POST /api/event-admin/events/{event_id}/news`, `PATCH /api/event-admin/events/{event_id}/news/{news_id}`, `DELETE /api/event-admin/events/{event_id}/news/{news_id}` | `app/api/event_admin.py`, `app/services/event_admin.py`, `app/core/dependencies.py` | `tests/test_news_admin.py` |
| Проверка доступности | `GET /health`, `GET /api/health` | `app/main.py` | `tests/test_health.py` |

## Нефункциональные требования

| Требование | Реализация | Проверка |
| ---------- | ---------- | -------- |
| Пароли не хранятся в открытом виде | `pwdlib` (Argon2), `app/services/auth.py` | `tests/test_auth_service.py`, `tests/test_auth.py` |
| Сессия в HttpOnly-cookie, JWT HS256 | `app/services/auth.py`, `app/core/config.py` | `tests/test_auth.py` |
| Смена пароля завершает сессии | `auth_version` в JWT и `users.auth_version` | `tests/test_account_changes.py` |
| Доступ по ролям и правам | `app/core/dependencies.py`, таблицы RBAC | `tests/test_rbac_access.py`, `tests/test_event_admin.py` |
| Ошибки без утечки внутренних деталей | Обработчики FastAPI, `{"detail": "..."}` | `tests/test_auth.py`, `tests/test_users_api.py` |
| Логи без query string, тел, cookie и Authorization | `app/main.py`, `app/core/logging.py` | `tests/test_logging.py` |
| CORS только для разрешённых origin | `CORSMiddleware`, `CORS_ALLOWED_ORIGINS` в `app/main.py` | Ручная проверка запроса с разрешённого и запрещённого origin |
| Схема БД меняется миграциями | `migrations/`, Alembic | `tests/test_auth_migration.py`, ручная проверка `alembic upgrade head` |
| Контракт API соответствует коду | `api/openapi.yaml` генерируется из `app.openapi()` | `python -m pytest -q`, сравнение с `/openapi.json` |

## Известные разрывы

| Разрыв | Влияние | Статус |
| ------ | ------- | ------ |
| `GET /api/db/events/{event_id}/posts` читает отсутствующие `social_posts` и `artist_social_sources` | Эндпоинт не работает на схеме из миграций | Требуется миграция и модель |
| `POST /api/users/me/event-submissions` создаёт событие с `kudago_id = 0` при одобрении | Второе одобренное предложение нарушает уникальность `events.kudago_id` | Требуется отдельное решение |
| Автоматического CI нет | Проверки выполняются локально перед PR | Вне текущего объёма |
