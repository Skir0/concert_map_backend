# API чата поддержки

Чат поддержки доступен авторизованным пользователям через REST API и
WebSocket. Авторизация выполняется cookie `users_access_token`, полученной при
`POST /api/auth/login`.

## REST API

- `POST /api/support/chats` — создать или получить активный чат;
- `GET /api/support/chats` — список чатов пользователя с фильтром по статусу,
  курсорной пагинацией и данными о непрочитанных сообщениях;
- `GET /api/support/chats/{chat_id}` — данные чата;
- `GET /api/support/chats/{chat_id}/messages` — история сообщений с курсорной
  пагинацией;
- `POST /api/support/chats/{chat_id}/close` — закрыть чат;
- `POST /api/support/chats/{chat_id}/read` — сохранить позицию чтения для
  пользователя;
- `POST /api/support/admin/chats/{chat_id}/read` — сохранить позицию чтения для
  администратора.

Тело запроса маркера чтения опционально:

```json
{"last_read_message_id": 42}
```

Если тело не передано или `last_read_message_id` отсутствует, сервис сохраняет
актуальный последний ID сообщения чата. Ответ содержит `chat_id`, `user_id`,
`last_read_message_id` и `updated_at`.

Администраторские операции находятся под `/api/support/admin` и требуют роли
`admin`: просмотр чатов и сообщений, смена статуса, назначение администратора и
обновление позиции чтения.

## WebSocket API

Подключение к чату: `ws(s)://<host>/ws/support`. Cookie авторизации передаётся
браузером автоматически при handshake.

Входящие события имеют формат:

```json
{
  "event": "join_chat",
  "request_id": "optional-id",
  "data": {"chat_id": 1}
}
```

Поддерживаются события `join_chat`, `leave_chat`, `send_message`, `sync` и
`mark_read`. Сервер отвечает событиями `connection_ready`, `chat_joined`,
`chat_left`, `message_sent`, `new_message`, `chat_updated`, `read_updated`,
`sync_result` или `message_error`.

Для `send_message` передаются `chat_id`, уникальный `client_message_id` и
`body`. Для `mark_read` передаётся `chat_id` и необязательный
`last_read_message_id`. После переподключения используйте `sync` с
`after_message_id`, чтобы получить пропущенные сообщения. WebSocket отвечает
только за realtime-доставку; источником истины остаётся REST API и PostgreSQL.

## Уведомления в реальном времени

Отдельный WebSocket endpoint `/ws/notifications` использует ту же cookie-сессию.
После успешной авторизации сервер отправляет `connection_ready`. При публикации
новой глобальной новости пользователь получает событие:

```json
{
  "event": "global_news_created",
  "data": {"news": {"id": 1, "title": "..."}}
}
```

Событие является дополнительным realtime-уведомлением: актуальная новость
остаётся доступна через REST API ленты новостей.
