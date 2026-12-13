# Документация ConcertMap

Оглавление проектной документации. Документация ведётся в этом репозитории
рядом с кодом и меняется через pull request.

## Навигация

| Раздел | Документ | Что внутри |
| ------ | -------- | ---------- |
| Правила работы | [`CONTRIBUTING.md`](../CONTRIBUTING.md) | Ветки, коммиты, pull request, ревью, релизы |
| План релизов | [`release-plan.md`](release-plan.md) | Состав, демонстрации и открытые продуктовые решения |
| Требования | [`requirements/traceability.md`](requirements/traceability.md) | Связь возможностей с эндпоинтами, кодом и тестами |
| Архитектура | [`adr/ADR-0001-technology-stack.md`](adr/ADR-0001-technology-stack.md) | Стек, версии, альтернативы |
| Архитектура | [`adr/ADR-0002-modular-monolith.md`](adr/ADR-0002-modular-monolith.md) | Монолит и границы доменных областей |
| Архитектура | [`adr/ADR-0003-timepad-api-integration.md`](adr/ADR-0003-timepad-api-integration.md) | Интеграция с внешним API Timepad |
| Архитектура | [`c4/README.md`](c4/README.md) | C4-диаграммы уровней 1–2 |
| API | [`../api/openapi.yaml`](../api/openapi.yaml) | Контракт API (OpenAPI 3.1) |
| API | [`support.md`](support.md) | REST и WebSocket API чата поддержки |
| Интеграция | [`timepad-transition.md`](timepad-transition.md) | Контракт и переход на Timepad |
| API | Swagger UI на `/docs` | Интерактивная документация (только при `ENABLE_API_DOCS=true`) |
| База данных | [`database.md`](database.md) | Подключение, миграции, таблицы и ограничения |
| База данных | [`uml/schema.svg`](uml/schema.svg) | ER-диаграмма логической схемы |
| Сценарии | [`uml/use-cases.svg`](uml/use-cases.svg) | Диаграмма вариантов использования |
| Развёртывание | [`deployment.md`](deployment.md) | Docker Compose, переменные окружения, диагностика |
| Безопасность | [`security/README.md`](security/README.md) | Проверка по OWASP: отчёт, матрица доступа, скрипт проверки, ZAP |
| Хранилище | [`storage/`](storage/) | Копии документов, которые ведутся в общем хранилище |

## Архитектура

- [ADR-0001. Стек технологий](adr/ADR-0001-technology-stack.md)
- [ADR-0002. Модульный монолит](adr/ADR-0002-modular-monolith.md)
- [ADR-0003. Интеграция с Timepad](adr/ADR-0003-timepad-api-integration.md)
- [C4: контекст и контейнеры](c4/README.md)
- [ER-диаграмма](uml/schema.svg) и [описание БД](database.md)

## API

Контракт API хранится в [`api/openapi.yaml`](../api/openapi.yaml) и
генерируется из приложения FastAPI (`app.openapi()`). Swagger UI `/docs`, ReDoc
`/redoc` и `/openapi.json` открываются только при `ENABLE_API_DOCS=true`
(локальная разработка); на стенде выпуска они закрыты (OWASP API9).

Маршруты прокси и синхронизации Timepad описаны в
[`ADR-0003`](adr/ADR-0003-timepad-api-integration.md) и
[`timepad-transition.md`](timepad-transition.md).

Аутентификация — HttpOnly-cookie `users_access_token` с JWT (HS256). Cookie
устанавливает `POST /api/auth/login`; срок действия задаётся
`ACCESS_TOKEN_EXPIRE_MINUTES` (по умолчанию 60 минут). Ошибки приложения
возвращаются как `{"detail": "..."}`; ошибки валидации — HTTP 422.

Краткое описание REST и WebSocket API чата поддержки приведено в
[`support.md`](support.md). Поддерживаются REST-маркеры чтения для пользователя
и администратора. WebSocket endpoints: `/ws/support` для сообщений и
`/ws/notifications` для realtime-уведомлений о глобальных новостях.

Администратор заменяет роль пользователя через
`PATCH /api/admin/users/{user_id}/roles`; допустимые значения — `user`,
`event-admin`, `admin`. Изменение записывается в аудит-журнал.

## Документы в хранилище

Эти документы ведутся в общем хранилище команды. В репозитории лежат копии для
навигации; при расхождении источником истины считается версия в хранилище.

| Документ | Копия |
| -------- | ----- |
| Устав проекта | [`storage/project-charter.pdf`](storage/project-charter.pdf) |
| План управления рисками (RMP) | [`storage/risk-management-plan.docx`](storage/risk-management-plan.docx) |

## Как поддерживать документацию

- Изменение поведения, API или схемы БД сопровождается изменением
  соответствующего документа в том же pull request.
- Диаграммы PlantUML меняются вместе с кодом или миграцией, которые они
  описывают. Исходники: [`uml/schema.puml`](uml/schema.puml),
  [`c4/c4-context.puml`](c4/c4-context.puml),
  [`c4/c4-container.puml`](c4/c4-container.puml); готовая диаграмма сценариев —
  [`uml/use-cases.svg`](uml/use-cases.svg).
- Архитектурно значимое решение фиксируется в ADR до или вместе с реализацией.
- Ссылки на внешние системы и документы не дублируют содержимое, а указывают
  источник.
