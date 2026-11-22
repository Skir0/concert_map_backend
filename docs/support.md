# API чата поддержки

Чат поддержки доступен авторизованным пользователям через REST API и
WebSocket. Авторизация выполняется cookie `users_access_token`, полученной при
`POST /api/auth/login`.

## REST API

- `POST /api/support/chats` — создать или получить чат;
- `GET /api/support/chats` — список чатов пользователя;
- `GET /api/support/chats/{chat_id}` — данные чата;
- `GET /api/support/chats/{chat_id}/messages` — история сообщений;
- `POST /api/support/chats/{chat_id}/close` — закрыть чат.

Администраторские операции находятся под `/api/support/admin` и требуют роли
`admin`: просмотр чатов и сообщений, смена статуса и назначение администратора.

## WebSocket API

Подключение: `ws(s)://<host>/ws/support`. Cookie авторизации передаётся
браузером автоматически при handshake.

Входящие события имеют формат:

```json
{
  "event": "join_chat",
  "request_id": "optional-id",
  "data": {"chat_id": 1}
}
```

Поддерживаются события `join_chat`, `leave_chat`, `send_message` и `sync`.
Сервер отвечает событиями `connection_ready`, `chat_joined`, `chat_left`,
`message_sent`, `new_message`, `chat_updated`, `sync_result` или
`message_error`.

Для `send_message` передаются `chat_id`, уникальный `client_message_id` и
`body`. После переподключения используйте `sync` с `after_message_id`, чтобы
получить пропущенные сообщения. WebSocket отвечает только за realtime-доставку;
источником истины остаётся REST API и PostgreSQL.
