# Матрица доступа ConcertMap API

Строки — операции из контракта [`api/openapi.yaml`](../../api/openapi.yaml)
(91 операция), а также WebSocket и служебные адреса. Столбцы — роли. В последнем
столбце — автотест, который проверяет клетку при каждом запуске
`./scripts/security-check.sh`.

Покрытие: **каждая клетка «нет» проверена автотестом**, как и каждый объект с
идентификатором, к которому у роли есть доступ «свои» или «назнач.»
(тест «Б не может прочитать, изменить или удалить объект А»).

## Роли и тестовые пользователи

| Роль | Тестовый пользователь | Примечание |
| --- | --- | --- |
| Аноним | — | без cookie `users_access_token` |
| `user` | студент А `user@example.com`, студент Б `user-b@example.com` | роль по умолчанию при регистрации |
| `event-admin` | `event-admin@example.com` | имеет также роль `user`; управляет только назначенными событиями (`event_admin_events`) |
| `admin` | `admin@example.com` | глобальный доступ; право `users:read` |
| Telegram-бот | — | служебные операции `/api/internal/telegram/*`: заголовок `X-Telegram-Moderation-Token` + `telegram_user_id` из `TELEGRAM_ADMIN_IDS` |

Пользователи стенда создаются только в тестовом окружении скриптом
[`scripts/seed_test_users.py`](../../scripts/seed_test_users.py)
(`SEED_TEST_USERS=true`, пароль из `TEST_PASSWORD`). Автотесты создают таких же
пользователей в собственной временной схеме БД (фикстура `matrix`).

## Правило ответов

| Ситуация | Код |
| --- | --- |
| Защищённая операция без входа, с поддельным, чужим (`iss`) или отозванным токеном | **401** |
| Операция не для этой роли | **403** |
| Чужой объект (чат поддержки, заявка на событие, событие и новость другого event-admin) | **403**; несуществующий объект — 404 |
| WebSocket без входа | закрытие с кодом **1008** |

Обозначения: **да** — разрешено; **нет** — запрещено по правилу выше; **свои** —
только объекты текущего пользователя; **назнач.** — только события, назначенные
этому event-admin.

## Тесты

Файл [`tests/security/test_access_matrix.py`](../../tests/security/test_access_matrix.py)
(далее `M`):

| Тест | Что проверяет | Клеток |
| --- | --- | ---: |
| `M::test_anonymous_gets_401` | каждая защищённая операция без входа → 401 | 63 |
| `M::test_anonymous_avatar_upload_gets_401` | загрузка аватара без входа → 401 | 1 |
| `M::test_invalid_session_cookie_gets_401` | пустой, мусорный и `alg=none` токен → 401 | 3 |
| `M::test_admin_operation_forbidden_for_role` | каждая операция администратора для `user` и `event-admin` → 403 | 56 |
| `M::test_event_admin_operation_forbidden_for_user` | каждая операция event-admin для `user` → 403 | 9 |
| `M::test_role_cannot_be_self_assigned` | роль нельзя выдать себе: операцией admin или лишним полем `roles` | 1 (3 проверки) |
| `M::test_method_change_does_not_open_operation` | смена метода (`GET` → `PUT`/`DELETE`) → 403/405 | 4 |
| `M::test_allowed_cells_are_open` | контроль: клетки «да» работают (отказ не универсальный) | 9 |
| `M::test_idor_support_chat_of_another_student` | Б читает, помечает прочитанным, закрывает чат А → 403; чат А не в списке Б | 1 |
| `M::test_idor_foreign_submission_403` | Б читает заявку А → 403; в списке Б её нет | 1 |
| `M::test_idor_event_admin_cannot_touch_foreign_event` | event-admin читает, меняет, удаляет чужое событие и его новости → 403 | 1 |
| `M::test_idor_subscription_of_another_student` | Б не видит и не снимает подписку А | 1 |
| `M::test_idor_group_invite_link_of_another_student` | Б не получает ссылку-приглашение в группу А | 1 |
| `M::test_websocket_requires_login` | `/ws/support`, `/ws/notifications` без входа → 1008 | 2 |

Файл [`tests/security/test_hardening.py`](../../tests/security/test_hardening.py) — регрессии
исправленных замечаний: выход отзывает токены, `iss`, закрытая документация API,
ошибки Timepad, журнал отказов. Плюс существующие тесты, указанные в таблицах.

## Auth и учётная запись

| Операция | Аноним | user | event-admin | admin | Тест |
| --- | --- | --- | --- | --- | --- |
| `POST /api/auth/register` | да | да | да | да | `tests/test_auth.py::test_register_login_me_logout`, `M::test_role_cannot_be_self_assigned` |
| `GET /api/auth/verify-email` | да (по токену) | да | да | да | `tests/test_email_verification.py::test_bad_confirmation_does_not_verify` |
| `POST /api/auth/login` | да (5 неудач / 15 мин → 429; демо-аккаунты вне теста → 401) | да | да | да | `tests/test_login_limiter.py`, `tests/test_auth_service.py::test_demo_accounts_sign_in_only_in_test_environment` |
| `GET /api/auth/me` | нет | свои | свои | свои | `M::test_anonymous_gets_401`, `M::test_invalid_session_cookie_gets_401` |
| `POST /api/auth/logout` | да | свои (отзывает все токены) | свои | свои | `tests/security/test_hardening.py::test_logout_revokes_issued_tokens` |
| `POST /api/auth/change-email/request` | нет | свои | свои | свои | `M::test_anonymous_gets_401` |
| `POST /api/auth/change-password/request` | нет | свои | свои | свои | `M::test_anonymous_gets_401` |
| `POST /api/auth/change-email/confirm` | да (по токену из письма) | да | да | да | `tests/test_account_changes.py` |
| `POST /api/auth/change-password/confirm` | да (по токену из письма) | да | да | да | `tests/test_account_changes.py` |

## Пользователи и профиль

| Операция | Аноним | user | event-admin | admin | Тест |
| --- | --- | --- | --- | --- | --- |
| `GET /api/users` | нет | нет | нет | да | `M::test_anonymous_gets_401`, `M::test_admin_operation_forbidden_for_role`, `M::test_allowed_cells_are_open` |
| `GET /api/users/{user_id}` | нет | нет | нет | да | `M::test_anonymous_gets_401`, `M::test_admin_operation_forbidden_for_role`, `M::test_allowed_cells_are_open` |
| `DELETE /api/users/{user_id}` | нет | нет | нет | да | `M::test_anonymous_gets_401`, `M::test_admin_operation_forbidden_for_role` |
| `GET /api/users/count` | нет | да | да | да | `M::test_anonymous_gets_401`, `M::test_allowed_cells_are_open` |
| `GET /api/users/me/events`, `/me/news`, `/me/groups` | нет | свои | свои | свои | `M::test_anonymous_gets_401`, `tests/test_profile_lists.py::test_profile_lists_use_only_current_users_applications` |
| `PATCH /api/users/me/name`, `/me/age`, `/me/city` | нет | свои | свои | свои | `M::test_anonymous_gets_401`, `M::test_role_cannot_be_self_assigned` |
| `PUT /api/users/me/avatar` | нет | свои | свои | свои | `M::test_anonymous_avatar_upload_gets_401` |
| `DELETE /api/users/me/avatar` | нет | свои | свои | свои | `M::test_anonymous_gets_401` |
| `POST /api/users/me/event-submissions` | нет | свои | свои | свои | `M::test_anonymous_gets_401` |
| `GET /api/users/me/event-submissions` | нет | свои | свои | свои | `M::test_anonymous_gets_401`, `M::test_idor_foreign_submission_403` |
| `GET /api/users/me/event-submissions/{submission_id}` | нет | свои (чужая → 403) | свои | свои | `M::test_anonymous_gets_401`, `M::test_idor_foreign_submission_403` |

## События, поиск, новости

| Операция | Аноним | user | event-admin | admin | Тест |
| --- | --- | --- | --- | --- | --- |
| `GET /api/events`, `/api/events/upcoming`, `/api/events/cities` | да | да | да | да | `tests/test_sync_and_events.py::test_events_endpoint_rejects_invalid_date` |
| `GET /api/events/{event_id}`, `/api/events/{event_id}/news` | да | да | да | да | `tests/test_event_news.py` |
| `GET`, `POST`, `DELETE /api/events/{event_id}/subscription` | нет | свои | свои | свои | `M::test_anonymous_gets_401`, `M::test_idor_subscription_of_another_student` |
| `GET /api/db/events/`, `/{event_id}`, `/{event_id}/posts` | да | да | да | да | публичные данные; `limit` ≤ 100 — скрипт проверки, шаг 2 |
| `GET /api/timepad/events/`, `/{event_id}` | да | да | да | да | `tests/security/test_hardening.py::test_timepad_errors_are_not_passed_through` |
| `GET /api/search` | да | да | да | да | `tests/test_search.py`; спецсимволы — скрипт проверки, шаг 2 |
| `GET /api/geocoding/search` | да | да | да | да | `tests/test_geocoding.py` |
| `GET /api/news/global` | нет | да | да | да | `M::test_anonymous_gets_401` |
| `GET`, `PUT /api/preferences/language` | да | да | да | да | `tests/test_language_preferences.py` |

## Группы

| Операция | Аноним | user | event-admin | admin | Тест |
| --- | --- | --- | --- | --- | --- |
| `POST /api/db/groups/` | нет | да | да | да | `M::test_anonymous_gets_401` |
| `GET /api/db/groups/?event_id=` | да, без ссылки-приглашения | да; ссылка — только в своих группах | как user | да, со ссылками | `tests/test_groups.py::test_invite_link_is_visible_only_to_members_and_admins`, `M::test_idor_group_invite_link_of_another_student` |
| `GET /api/db/groups/{group_id}/telegram-info` | да, `invite_url = null` | ссылка — только участнику | как user | да | `tests/test_telegram_groups.py::test_group_info_endpoint_returns_telegram_details` |
| `POST /api/db/groups/{group_id}/applications` | нет | да (лимит участников) | да | да | `M::test_anonymous_gets_401`, `tests/test_groups.py` (одновременные вступления) |

## Event-admin

| Операция | Аноним | user | event-admin | admin | Тест |
| --- | --- | --- | --- | --- | --- |
| `GET /api/event-admin/events` | нет | нет | назнач. | да | `M::test_anonymous_gets_401`, `M::test_event_admin_operation_forbidden_for_user`, `M::test_allowed_cells_are_open` |
| `POST /api/event-admin/events` | нет | нет | да | да | `M::test_anonymous_gets_401`, `M::test_event_admin_operation_forbidden_for_user` |
| `PATCH`, `DELETE /api/event-admin/events/{event_id}` | нет | нет | назнач. (чужое → 403) | да | `M::test_event_admin_operation_forbidden_for_user`, `M::test_idor_event_admin_cannot_touch_foreign_event` |
| `GET`, `POST /api/event-admin/events/{event_id}/news` | нет | нет | назнач. | да | `M::test_event_admin_operation_forbidden_for_user`, `M::test_idor_event_admin_cannot_touch_foreign_event` |
| `GET`, `PATCH`, `DELETE /api/event-admin/events/{event_id}/news/{news_id}` | нет | нет | назнач. | да | `M::test_event_admin_operation_forbidden_for_user`, `M::test_idor_event_admin_cannot_touch_foreign_event` |

## Администратор

Роутеры `/api/admin/*`, `/api/sync/*`, `/api/support/admin/*` защищены
`require_admin` на уровне роутера. Каждая операция проверена для анонима (401),
`user` и `event-admin` (403).

| Операция | Аноним | user | event-admin | admin | Тест |
| --- | --- | --- | --- | --- | --- |
| `GET`, `POST /api/admin/news`; `GET`, `PATCH`, `DELETE /api/admin/news/{news_id}` | нет | нет | нет | да | `M::test_admin_operation_forbidden_for_role`, `tests/test_news_admin.py` |
| `GET /api/admin/event-submissions`, `/{submission_id}`; `PATCH …/approve`, `…/reject` | нет | нет | нет | да | `M::test_admin_operation_forbidden_for_role` |
| `GET /api/admin/users`, `/{user_id}`; `PATCH /api/admin/users/{user_id}/roles` | нет | нет | нет | да | `M::test_admin_operation_forbidden_for_role`, `tests/test_users_api.py::test_admin_can_update_user_roles` |
| `GET /api/admin/groups`, `/{group_id}`; `PATCH /api/admin/groups/{group_id}` | нет | нет | нет | да | `M::test_admin_operation_forbidden_for_role`, `M::test_allowed_cells_are_open` |
| `PATCH /api/admin/applications/{application_id}` | нет | нет | нет | да | `M::test_admin_operation_forbidden_for_role` |
| `POST /api/sync/timepad`, `/api/sync/timepad/{city}`; `GET /api/sync/timepad/{sync_id}` | нет | нет | нет | да | `M::test_admin_operation_forbidden_for_role` |
| `GET /api/support/admin/chats`, `/{chat_id}`, `/{chat_id}/messages` | нет | нет | нет | да | `M::test_admin_operation_forbidden_for_role`, `M::test_allowed_cells_are_open` |
| `POST …/chats/{chat_id}/read`; `PATCH …/status`, `…/assignee` | нет | нет | нет | да | `M::test_admin_operation_forbidden_for_role` |

## Поддержка

| Операция | Аноним | user | event-admin | admin | Тест |
| --- | --- | --- | --- | --- | --- |
| `POST`, `GET /api/support/chats` | нет | свои | свои | свои | `M::test_anonymous_gets_401`, `M::test_idor_support_chat_of_another_student` |
| `GET /api/support/chats/{chat_id}`, `/messages` | нет | свои (чужой → 403) | свои | да (все) | `M::test_idor_support_chat_of_another_student` |
| `POST /api/support/chats/{chat_id}/close`, `/read` | нет | свои (чужой → 403) | свои | да (все) | `M::test_idor_support_chat_of_another_student` |
| WebSocket `/ws/support` | нет (1008) | свои чаты | свои чаты | все чаты | `M::test_websocket_requires_login`, `tests/test_support.py` |
| WebSocket `/ws/notifications` | нет (1008) | да | да | да | `M::test_websocket_requires_login` |

## Служебные операции Telegram-бота

| Операция | Без токена | Неверный токен | Токен, id не в списке | Токен и id из `TELEGRAM_ADMIN_IDS` | Тест |
| --- | --- | --- | --- | --- | --- |
| `GET /api/internal/telegram/event-submissions` | 422 (нет заголовка) | 401 | 403 | да | `tests/moderation/test_event_submission_flow.py::test_internal_telegram_api_checks_shared_token_and_allowlist` |
| `POST /api/internal/telegram/event-submissions/{submission_id}/review` | 422 | 401 | 403 | да | то же |

## Адреса вне контракта

| Адрес | Доступ | Тест / проверка |
| --- | --- | --- |
| `/docs`, `/redoc`, `/openapi.json`, `/support-test` | закрыты (404); открываются только при `ENABLE_API_DOCS=true` | `tests/security/test_hardening.py::test_api_docs_are_closed_by_default` |
| `/account`, `/account/*` | открыты всем | статические страницы; действия требуют токен из письма |
| `/media/avatars/{key}` | открыт всем | имя файла — случайный UUID, перебор нецелесообразен |
| `/`, `/health`, `/api/health` | открыты всем | проверка работоспособности |
