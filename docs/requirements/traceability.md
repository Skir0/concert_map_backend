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
| Прокси-доступ к событиям Timepad | `GET /api/timepad/events/`, `GET /api/timepad/events/{event_id}` | `app/api/timepad_events.py`, `app/services/timepad.py` | `tests/test_timepad_endpoints.py`, `tests/test_timepad_service.py` |
| Синхронизация событий Timepad и журнал запусков | `POST /api/sync/timepad`, `POST /api/sync/timepad/{city}`, `GET /api/sync/timepad/{sync_id}` | `app/api/sync.py`, `app/services/event_sync.py`, `app/services/sync_worker.py`, `app/services/timepad.py`, `app/schemas/timepad_event.py` | `tests/test_sync_and_events.py`, `tests/test_sync_window.py`, `tests/test_sync_worker.py`, `tests/test_event_sync.py`, `tests/test_timepad_payload.py` |
| Автоматическая синхронизация полного каталога каждые 8 часов и очистка событий старше 3 календарных месяцев с зависимыми группами | Фоновая задача FastAPI; интервал `TIMEPAD_SYNC_INTERVAL_SECONDS` | `app/main.py`, `app/services/sync_worker.py`, `app/services/event_sync.py`, `app/services/timepad.py` | `tests/test_sync_worker.py`, `tests/test_event_retention.py`, `tests/test_sync_window.py` |
| Выбор и сохранение языка интерфейса RU/BE/EN | `GET/PUT /api/preferences/language` | `app/api/language_preferences.py`, `app/services/language_preference.py`, `concert_map_frontend/src/contexts/LanguageContext.tsx` | `tests/test_language_preferences.py`, `concert_map_frontend/tests/LanguageContext.test.tsx` |
| Просмотр событий из локальной базы и фильтры по названию, исполнителю, месту | `GET /api/db/events/`, `GET /api/db/events/{event_id}` | `app/api/db_events.py`, `app/services/events.py` | `tests/test_event_filters.py`, `tests/test_sync_and_events.py` |
| Создание группы, список групп, вступление в группу | `POST /api/db/groups/`, `GET /api/db/groups/`, `POST /api/db/groups/{group_id}/applications` | `app/api/groups.py`, `app/services/groups.py`, `app/services/telegram_groups.py` | `tests/test_groups.py`, `tests/test_telegram_groups.py` |
| Профиль и личные списки пользователя | `GET /api/users/me/events`, `GET /api/users/me/groups`, `GET /api/users/me/news`, `PATCH /api/users/me/name`, `PATCH /api/users/me/age`, `PATCH /api/users/me/city` | `app/api/users.py`, `app/services/groups.py` | `tests/test_profile.py`, `tests/test_profile_lists.py` |
| Предложение события на модерацию и просмотр своих предложений | `POST /api/users/me/event-submissions`, `GET /api/users/me/event-submissions`, `GET /api/users/me/event-submissions/{submission_id}` | `app/api/users.py`, `app/services/event_submission.py` | `tests/moderation/test_event_submission_flow.py` |
| Модерация предложений: очередь, одобрение, отклонение | `GET /api/admin/event-submissions`, `GET /api/admin/event-submissions/{submission_id}`, `PATCH /api/admin/event-submissions/{submission_id}/approve`, `PATCH /api/admin/event-submissions/{submission_id}/reject` | `app/api/admin.py`, `app/services/event_submission.py` | `tests/moderation/test_event_submission_flow.py`, `tests/test_rbac_access.py` |
| Управление пользователями, группами и заявками администратором | `GET /api/admin/users`, `GET /api/admin/users/{user_id}`, `DELETE /api/users/{user_id}`, `GET /api/admin/groups`, `GET /api/admin/groups/{group_id}`, `PATCH /api/admin/groups/{group_id}`, `PATCH /api/admin/applications/{application_id}` | `app/api/admin.py`, `app/api/users.py` | `tests/test_users_api.py`, `tests/test_rbac_access.py` |
| Управление ролью пользователя администратором | `PATCH /api/admin/users/{user_id}/roles` | `app/api/admin.py`, `app/schemas/admin.py`, таблицы RBAC и аудит | `tests/test_users_api.py`, `tests/test_rbac_access.py` |
| Административное CRUD новостей | `GET /api/admin/news`, `POST /api/admin/news`, `GET/PATCH/DELETE /api/admin/news/{news_id}` | `app/api/admin.py`, `app/services/news.py`, `app/schemas/news.py` | `tests/test_news_admin.py`, `tests/test_news.py` |
| Маркеры чтения и realtime-связь поддержки | `POST /api/support/chats/{chat_id}/read`, `POST /api/support/admin/chats/{chat_id}/read`, `/ws/support`, `/ws/notifications` | `app/api/support.py`, `app/api/support_ws.py`, `app/api/notifications_ws.py`, `app/services/support.py` | `tests/test_support.py` |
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
| Персональный язык не требует учётной записи; backend cookie доступна только для поддерживаемого языка | Cookie `lang`, HttpOnly, SameSite=Lax, срок 1 год; localStorage как быстрый браузерный источник | `tests/test_language_preferences.py`, `concert_map_frontend/tests/LanguageContext.test.tsx` |

## Дизайн и хранение языка

Визуальный макет переключателя для широкого и мобильного экранов находится в
`concert_map_frontend/docs/design/language-selector.svg`. Выбор размещён поверх
карты рядом с поиском; названия языков показаны на родных языках. Переключение
применяется сразу и не переводит названия событий, площадок или другой внешний
контент.

| Вариант хранения | Преимущества | Ограничения |
| ---------------- | ------------ | ----------- |
| `localStorage` | Быстро восстановить выбор в браузере без запроса и авторизации | Не синхронизируется между браузерами и устройствами |
| `sessionStorage` | Изолирован от других вкладок | Сбрасывается после закрытия вкладки/сеанса |
| Cookie, доступная JavaScript | Может передаваться серверу автоматически | Доступна скриптам страницы; не нужна для текущего SPA |
| Настройки профиля в БД | Можно синхронизировать между устройствами | Требует учётную запись и миграцию; выбор гостя не сохраняется |

Используются `localStorage` для немедленного восстановления на этом устройстве
и backend cookie `lang` (HttpOnly, SameSite=Lax, год) для сохранения выбора
независимо от авторизации. При первом запуске без локального выбора клиент
запрашивает cookie через `GET /api/preferences/language`; каждое новое значение
сразу сохраняется локально и отправляется через `PUT /api/preferences/language`.

## Сценарии использования

### Автоматическое обновление каталога

1. При запуске backend планировщик создаёт полный запуск Timepad; далее запуск
   повторяется с интервалом 8 часов по умолчанию.
2. Backend получает все страницы событий из окна от текущего времени до трёх
   месяцев вперёд и добавляет только новые с валидными координатами.
   Существующие записи не обновляются, удалённые администратором не возвращаются.
3. Только после успешной загрузки и сохранения backend удаляет события с датой
   начала раньше текущего времени минус три календарных месяца. Связанные группы
   и зависимые записи удаляются через ORM-каскады и внешние ключи.
4. При ошибке Timepad запуск отмечается как неуспешный, сохранённый каталог не
   очищается, а следующая попытка выполняется по расписанию.

### Выбор языка интерфейса

1. Гость или пользователь выбирает «Русский», «Беларуская» или «English» в
   переключателе в верхней части карты; интерфейс меняется сразу, без
   перезагрузки.
2. Frontend сохраняет код языка в localStorage, чтобы мгновенно восстановить
   выбор при следующем открытии, и отправляет его в `PUT
   /api/preferences/language`.
3. Backend записывает выбранное значение в HttpOnly-cookie `lang` на один год.
   При отсутствии cookie `GET /api/preferences/language` возвращает русский
   язык; недопустимые коды не принимаются.
4. Переводятся только элементы интерфейса; названия событий, площадок,
   городов и другой контент внешних источников остаются без изменений.

## Известные разрывы

| Разрыв | Влияние | Статус |
| ------ | ------- | ------ |
| `GET /api/db/events/{event_id}/posts` читает отсутствующие `social_posts` и `artist_social_sources` | Эндпоинт не работает на схеме из миграций | Требуется миграция и модель |
| Автоматического CI нет | Проверки выполняются локально перед PR | Вне текущего объёма |
