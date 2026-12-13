# Изменения кода по итогам проверки OWASP

Все правки кода и конфигурации, сделанные по замечаниям из
[`owasp-review.md`](owasp-review.md), с объяснением, что изменено и зачем.
Номера замечаний (SEC-NN) совпадают с разделом 7 отчёта. Там, где тест
проверяет исправление, он указан.

Репозитории: **backend** — `concert_map_backend` (пути без префикса),
**frontend** — `concert_map_frontend` (пути с префиксом `frontend/`).

## Сводка

| Замечание | Важность | Что сделано | Файлы |
| --- | --- | --- | --- |
| SEC-01 | Критичное | Демо-аккаунты без паролей и без входа вне тестового окружения; тестовые пользователи только в тестовом окружении | `app/services/auth.py`, `app/core/config.py`, `migrations/versions/1a2b3c4d5e6f_seed_demo_data.py`, `migrations/versions/h1a2b3c4d5e6_disable_demo_account_passwords.py`, `scripts/seed_test_users.py`, `Dockerfile`, `docs/deployment.md` |
| SEC-02 | Высокое | Ограничение неудачных попыток входа | `app/services/login_limiter.py`, `app/api/auth.py` |
| SEC-03 | Высокое | Порт PostgreSQL только на `127.0.0.1` | `deploy/docker-compose.yml` |
| SEC-04 | Высокое | Ссылка-приглашение в Telegram-группу только участникам и администраторам | `app/api/groups.py`, `app/core/dependencies.py`, `frontend/src/components/layout/VenueSidebar.tsx` |
| SEC-06 | Среднее | Выход отзывает все выданные токены | `app/api/auth.py`, `app/core/dependencies.py` |
| SEC-08 | Среднее | Документация API и тестовая страница закрыты по умолчанию | `app/core/config.py`, `app/main.py` |
| SEC-09 | Среднее | Заголовки безопасности в nginx | `frontend/nginx.conf` |
| SEC-11 | Среднее | Ошибки Timepad → 502 | `app/api/timepad_events.py` |
| SEC-14 | Низкое | `iss` в JWT, сервер его проверяет | `app/services/auth.py`, `app/core/dependencies.py` |
| SEC-15 | Низкое | Отказы 403 пишутся в журнал с id пользователя | `app/core/dependencies.py`, `app/api/event_admin.py`, `app/api/users.py`, `app/services/support.py` |
| SEC-20 | Критичное (сканер) | Уязвимые dev-зависимости frontend обновлены | `frontend/package.json`, `frontend/package-lock.json` |
| SEC-21 | Критичное (сканер) | Образы без исправимых уязвимостей CRITICAL/HIGH | `Dockerfile`, `deploy/postgres/Dockerfile`, `frontend/Dockerfile`, `.trivyignore.yaml`, `scripts/security-check.sh` |
| SEC-22 | Низкое (сканер: generic-api-key) | Находка Gitleaks во frontend разобрана и принята | `frontend/.gitleaksignore` |
| SEC-23 | Высокое | Ошибки 500, найденные автотестами доступа | `app/api/users.py`, `app/services/avatars.py`, `app/schemas/auth.py` |
| SEC-13 | Низкое | Контракт `api/openapi.yaml` перегенерирован: 6 недостающих операций | `api/openapi.yaml` |

---

## SEC-01. Демо-аккаунты с опубликованными паролями

**Проблема.** Миграция `1a2b3c4d5e6f_seed_demo_data` создавала подтверждённые
аккаунты `admin@example.com` (роль admin), `user@example.com` и
`event-admin@example.com` с паролями, записанными в `docs/deployment.md`.
Миграции выполняются при каждом старте контейнера, поэтому эти аккаунты были
на любом стенде, включая стенд выпуска: вход администратором по паролю из
документации.

**Изменения.**

- `migrations/versions/1a2b3c4d5e6f_seed_demo_data.py`: из миграции удалены
  хеши паролей. На новой базе демо-аккаунты создаются с `password_hash = NULL`:
  войти в них нельзя, демо-данные (события, группы, заявки) остаются.
- `migrations/versions/h1a2b3c4d5e6_disable_demo_account_passwords.py` (новая):
  для баз, где seed уже выполнялся, обнуляет `password_hash` трёх демо-аккаунтов
  и увеличивает `auth_version`, тем самым отзывая уже выданные им токены.
  `downgrade` пароли намеренно не восстанавливает.
- `scripts/seed_test_users.py` (новый): тестовые пользователи для автотестов
  доступа (студенты А и Б, event-admin, admin). Работает только при
  `SEED_TEST_USERS=true`; пароль берётся из `TEST_PASSWORD` (не короче
  12 символов) и в репозиторий не попадает. Без флага скрипт ничего не делает.
- `Dockerfile`: скрипт копируется в образ и запускается после миграций.
  На стенде выпуска флаг не задаётся, поэтому запуск ничего не меняет.
- `app/core/config.py`: настройка `seed_test_users` (`SEED_TEST_USERS`),
  по умолчанию `False`.
- `app/services/auth.py`: константа `DEMO_ACCOUNT_EMAILS` (три демо-адреса) и
  проверка в `authenticate_user`. Вне тестового окружения вход в демо-аккаунт
  отклоняется **при любом состоянии базы**. Ответ такой же, как на неверный
  пароль, и по времени не отличается: пароль к этому моменту уже проверен.
  Email сравнивается без учёта регистра и пробелов.

  *Зачем, если миграция уже обнуляет пароли.* Миграция выполняется один раз.
  Повторный прогон `security-check.sh` 13.12.2026 показал, что на локальном
  стенде у `admin@example.com` снова стоит хеш пароля `admin1234` при
  `auth_version = 1`, и вход проходил (200). Ни один путь в коде этого не
  делает: `seed_test_users.py` выключен и не принял бы пароль короче
  12 символов, смена пароля увеличила бы `auth_version`. Значит, хеш попал в
  базу в обход приложения (ручной запрос или восстановление старой копии).
  Защита в коде закрывает такие случаи, не полагаясь на содержимое базы.
- `deploy/.env.example`, `docs/deployment.md`: пароли из документации удалены,
  описаны `SEED_TEST_USERS` и `TEST_PASSWORD`.

**Проверка.** `tests/test_auth_service.py::test_demo_accounts_sign_in_only_in_test_environment`
(три адреса и вариант с другим регистром, в тестовом окружении и вне его);
`scripts/security-check.sh`: вход `admin@example.com / admin1234` → 401.

## SEC-02. Перебор паролей не ограничен

**Проблема.** `POST /api/auth/login` позволял подбирать пароль без ограничений.
Повторная регистрация с уже занятым email тоже проверяла пароль, и это был
второй путь для перебора.

**Изменения.**

- `app/services/login_limiter.py` (новый): класс `LoginLimiter`. После
  5 неудачных попыток для одного email за 15 минут любой вход с этим email
  получает **429** с заголовком `Retry-After`, даже с правильным паролем:
  иначе перебор продолжался бы. Успешный вход до достижения лимита сбрасывает
  счётчик. Неизвестные email считаются так же, как зарегистрированные, поэтому
  лимит не раскрывает, какие адреса есть в системе. Размер памяти ограничен
  (не более 10 000 email, старые окна вытесняются).
  Блокировка пишется в журнал (`WARNING Sign-in blocked`) без email.
- `app/api/auth.py`:
  - `login`: `check` до проверки пароля, `record_failure` при неудаче,
    `record_success` при успехе;
  - `register`: путь повторной регистрации использует тот же лимит.
- `tests/conftest.py`: счётчик сбрасывается между тестами.

**Ограничение (SEC-19, принятый риск).** Счётчик хранится в памяти процесса и
считает попытки по email. При нескольких воркерах нужен общий счётчик (Redis),
а лимит по IP нужен против подбора одного пароля к многим email.

**Проверка.** `tests/test_login_limiter.py`; `security-check.sh`: шестой неверный
пароль подряд → 429.

## SEC-03. PostgreSQL доступен извне

**Проблема.** В `deploy/docker-compose.yml` порт был опубликован как
`5432:5432`, то есть на всех интерфейсах хоста, а в примере `.env` стоял пароль
`change-me`.

**Изменения.** `deploy/docker-compose.yml`: `127.0.0.1:${POSTGRES_PORT}:5432`,
то есть база доступна только с самого хоста. Комментарий в файле требует убрать
публикацию порта на сервере полностью.

**Проверка.** `security-check.sh`: `docker compose port postgres 5432` →
`127.0.0.1:5432`.

## SEC-04. Ссылка-приглашение в Telegram-группу выдавалась анониму

**Проблема.** `GET /api/db/groups/?event_id=` и
`GET /api/db/groups/{id}/telegram-info` возвращали `telegram_invite_url` любому
запросу без входа. По ссылке можно вступить в Telegram-чат в обход
`join_group`, то есть без проверки лимита участников и без записи в группе
приложения.

**Изменения.**

- `app/core/dependencies.py`:
  - `get_optional_user`: текущий пользователь для публичных операций; при
    отсутствии или ошибке cookie возвращает `None`, а не 401;
  - `user_is_admin`: обёртка над проверкой роли.
- `app/api/groups.py`:
  - `_groups_with_invite_access`: набор групп, ссылку которых пользователь может
    видеть. Администратор видит все группы, участник только свои (по
    `applications`), аноним ни одной. Список групп проверяется одним запросом;
  - `list_groups` и `get_telegram_group_info` обнуляют ссылку для остальных.
    Остальные поля ответа не меняются, контракт API прежний.
- `frontend/src/components/layout/VenueSidebar.tsx`: раньше без ссылки
  показывалась неактивная кнопка «Ссылка не доступна». Теперь кнопка
  «Вступить в группу» вызывает `POST /api/db/groups/{id}/applications`
  (`joinConcertGroup`), где сервер проверяет лимит участников, а затем
  перезагружает список групп: участник получает ссылку «Вступить в Telegram».
  Аноним видит «Войдите, чтобы вступить», при заполненной группе показывается
  «Группа заполнена». Список групп перезагружается и при входе или выходе
  (`user` в зависимостях эффекта).
- `frontend/src/contexts/LanguageContext.tsx`: переводы новых надписей.

**Проверка.** `tests/test_groups.py::test_invite_link_is_visible_only_to_members_and_admins`,
`tests/security/test_access_matrix.py::test_idor_group_invite_link_of_another_student`.

## SEC-06. Выход не отзывал токен

**Проблема.** `POST /api/auth/logout` только удалял cookie, а скопированный JWT
продолжал работать до истечения срока (60 минут).

**Изменения.** `app/api/auth.py`, `logout`: если запрос пришёл с действующим
токеном, `user.auth_version` увеличивается на 1. Сервер сверяет
`auth_version` из токена с БД (`app/core/dependencies.py`), поэтому все ранее
выданные токены пользователя перестают действовать. Отклонение отозванного
токена пишется в журнал (`revoked token for user_id=…`). Выход без cookie,
как и раньше, отвечает 204.

**Что осталось.** Токена обновления с ротацией нет, срок токена доступа
60 минут. Это записано как принятый риск в разделе 8 отчёта.

**Проверка.** `tests/security/test_hardening.py::test_logout_revokes_issued_tokens`.

## SEC-08. Документация API открыта на стенде выпуска

**Проблема.** `/docs`, `/redoc`, `/openapi.json` и тестовая страница чата
`/support-test` были доступны всем.

**Изменения.**

- `app/core/config.py`: настройка `enable_api_docs` (`ENABLE_API_DOCS`),
  по умолчанию `False`.
- `app/main.py`: `openapi_url`, `docs_url`, `redoc_url` равны `None`, если флаг
  выключен; роутер `/support-test` подключается только при включённом флаге.
- `deploy/.env.example`, `README.md`, `docs/README.md`, `docs/deployment.md`,
  `frontend/CONTRIBUTING.md`: флаг описан, для локальной разработки
  `ENABLE_API_DOCS=true`.

Контракт `api/openapi.yaml` по-прежнему генерируется через `app.openapi()`:
метод от флага не зависит.

**Проверка.** `tests/security/test_hardening.py::test_api_docs_are_closed_by_default`
(все четыре адреса → 404).

## SEC-09. Нет заголовков безопасности во фронтенде

**Изменения.** `frontend/nginx.conf`:

- `server_tokens off`: версия nginx не раскрывается;
- `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`,
  `Permissions-Policy` (камера, микрофон, платежи, USB отключены);
- `Cross-Origin-Opener-Policy: same-origin-allow-popups` (изоляция окна от
  других сайтов; всплывающее окно входа Google разрешено) и
  `Cross-Origin-Resource-Policy: same-origin`;
- `Content-Security-Policy` в режиме блокировки:
  `frame-ancestors 'none'; object-src 'none'; base-uri 'self'`. Эти директивы
  защищают от встраивания во фрейм (clickjacking), плагинов и подмены `<base>`
  и не затрагивают карты, API и WebSocket;
- полная политика (`default-src 'self'` с разрешёнными адресами Яндекс Карт,
  Google и API) пока выставлена как `Content-Security-Policy-Report-Only`.
  Её переводят в блокирующий режим, когда консоль браузера не показывает
  нарушений при работе карт, входа через Google и чата.

## SEC-11. Код ошибки Timepad пробрасывался клиенту

**Изменения.** `app/api/timepad_events.py`: при ошибке HTTP от Timepad клиент
получает **502** «Timepad API returned an error» вместо кода Timepad
(401, 403 и т. п. раньше выглядели как ошибка доступа к нашему API). Исходный
код ответа Timepad остаётся в журнале.

**Что осталось.** Лимит по умолчанию для `GET /api/events` и ограничение частоты
прокси (замечание остаётся открытым в части API4).

**Проверка.** `tests/security/test_hardening.py::test_timepad_errors_are_not_passed_through`.

## SEC-14. В JWT нет `iss`

**Изменения.**

- `app/services/auth.py`: константа `JWT_ISSUER = "concertmap-backend"`,
  `create_access_token` добавляет её в `iss`.
- `app/core/dependencies.py`: `jwt.decode(..., issuer=JWT_ISSUER,
  options={"require": ["sub", "exp", "iss"]})`. Токен без `iss` или с чужим
  `iss` получает 401.

**Последствие при выкатке.** Токены, выданные до обновления (без `iss`),
перестают приниматься, и пользователям нужно войти заново.

**Проверка.** `tests/security/test_hardening.py::test_token_without_our_issuer_is_rejected`,
`::test_access_token_contains_issuer`.

## SEC-15. Отказы в доступе без контекста в журнале

**Изменения.** В каждом месте, где сервер отвечает 403, добавлена запись
`WARNING Access denied: user_id=… …`:

- `app/core/dependencies.py`: недостаток права (`require_permission`), роли
  (`require_any_role`), неподтверждённый email;
- `app/api/event_admin.py`: функция `_deny_event` заменила пять одинаковых
  `HTTPException` и пишет, к какому событию запрошен доступ;
- `app/api/users.py`: чужая заявка на событие;
- `app/services/support.py`: чужой чат поддержки.

В журнал не попадают email, токены и тела запросов.

**Проверка.** `tests/security/test_hardening.py::test_access_denial_is_logged_without_secrets`.

## SEC-20. Уязвимые зависимости frontend (npm audit)

**Проблема.** `npm audit` находил 20 уязвимостей: 4 критичные (`cross-spawn`,
`tinypool`), 4 высокие (`brace-expansion`, `source-map-js`, `ws`), остальные
средние. Все они в инструментах разработки (vitest, eslint, vite-node), в
собранный бандл не попадают. Но они запускаются на машинах разработчиков и при
сборке образа.

**Изменения.** `frontend/package.json`, `frontend/package-lock.json`:

- `vitest` `^2.1.8` → `5.1.2`, `@vitest/coverage-v8` `^2.1.9` → `5.1.2`
  (`tinypool`, `vite-node`, `@vitest/mocker` и вложенный `vite` 5 исправляются
  только новой мажорной версией);
- `npm audit fix`: обновлены транзитивные `cross-spawn`, `brace-expansion`,
  `minimatch`, `glob`, `source-map-js`, `ws` в пределах разрешённых версий.

Результат: `npm audit` — 0 уязвимостей, в том числе среди dev-зависимостей.
Все тесты (`vitest run`, 16 файлов) и сборка (`npm run build`) проходят
в контейнере `node:22-alpine`.

**Известная проблема, не связанная с обновлением.** После прохождения всех
тестов процесс `vitest run` не завершается сам, видимо из-за таймера или
соединения, оставленного открытым в одном из тестов. Так было и на прежнем
vitest 2.1.9: эталонный прогон в том же контейнере тоже был остановлен
тайм-аутом через 300 с. Нужна отдельная задача для клиентской пары, например
найти виновника через `vitest run --reporter=hanging-process`.

## SEC-21. Уязвимости в образах (Trivy)

**Проблема.** Trivy `--severity CRITICAL,HIGH` нашёл исправимые уязвимости во
всех трёх образах:

| Образ | Находка |
| --- | --- |
| `concertmap-backend:local` | `setuptools` 70.3.0 из базового образа (CVE-2025-47273, HIGH) |
| `concertmap-frontend:local` | `busybox` 1.37.0-r31 из `nginx:stable-alpine` (HIGH) |
| `postgres:16` | 69 HIGH в пакетах Debian; `gosu` собран Go 1.24.6: 1 CRITICAL (CVE-2025-68121), 25 HIGH в stdlib |

**Изменения.**

- `Dockerfile` (backend): перед установкой зависимостей
  `pip install --upgrade "setuptools>=78.1.1"`.

  Находка Trivy после этого осталась, и разбор показал, откуда она берётся.
  В базовом `python:3.14-slim` setuptools нет вовсе, а установленный —
  84.2.1. Trivy читает SBOM, который pip поставляет вместе с собой
  (`pip/_vendor/bom.cdx.json`): там записан setuptools 70.3.0 как источник
  вложенного `pip/_vendor/pkg_resources`. Уязвимый модуль
  `setuptools/package_index.py` (CVE-2025-47273, `PackageIndex`) pip не
  вкладывает, в образе его нет. В последней версии pip (26.3.1) запись та же.
  Это ложное срабатывание, поэтому:
- `.trivyignore.yaml` (новый): исключение только для CVE-2025-47273 и только
  для `pkg:pypi/setuptools@70.3.0`, с обоснованием. Настоящий setuptools
  другой версии под исключение не попадает. Пересмотреть, когда pip обновит
  вложенный `pkg_resources`.
- `scripts/security-check.sh`: Trivy запускается с
  `--ignorefile .trivyignore.yaml`.
- `frontend/Dockerfile`: в итоговом образе `apk upgrade --no-cache` ставит
  исправления Alpine, вышедшие после сборки базового образа.
- `deploy/postgres/Dockerfile` (новый) и сервис `postgres` в
  `deploy/docker-compose.yml` (вместо готового `postgres:16` образ
  `concertmap-postgres:16` собирается локально):
  - `apt-get upgrade` ставит исправления Debian;
  - `gosu` удалён из образа, сервер работает от пользователя `postgres`
    (`USER postgres`). Официальный entrypoint вызывает `gosu` только при
    старте от root, чтобы сменить пользователя. При старте сразу от
    `postgres` он не нужен, и уязвимый бинарник исчезает вместе со всеми его
    находками. Каталог данных и том `postgres_data` в официальном образе уже
    принадлежат `postgres` (uid 999), поэтому существующие базы работают без
    миграции. Побочный плюс: процесс в контейнере больше не стартует от root;
  - из `scripts/security-check.sh` убрано исключение
    `--skip-files /usr/local/bin/gosu`: образ проверяется целиком.

Trivy запускается с `--ignore-unfixed`: уязвимости, для которых исправление
ещё не выпущено, обновлением не закрыть, их учитывают при следующем запуске.

## SEC-22. Находка Gitleaks во frontend

**Проблема.** Коммит `728466d` frontend добавил `.env` с
`VITE_YANDEX_MAPS_API_KEY` (файл удалён в `43b1c9a`, `.env` в `.gitignore`).

**Разбор.** Это ключ JavaScript API Яндекс Карт. Переменные `VITE_*` по
устройству Vite встраиваются в публичный бандл, поэтому ключ виден каждому
посетителю сайта и секретом не является. Защищают его ограничением по
HTTP Referer в кабинете разработчика Яндекса.

**Изменения.** `frontend/.gitleaksignore`: отпечаток находки с объяснением,
почему она принята. Новые находки в любых других файлах по-прежнему валят
проверку.

**Действие вне кода.** Включить для ключа ограничение по HTTP Referer (домены
стенда). Отвечает клиентская пара.

## SEC-23. Ошибки 500, найденные автотестами доступа

Автотесты матрицы доступа вызывают каждую операцию от каждой роли и нашли три
места, где корректный запрос заканчивался ответом 500 (A10). Все три связаны с
тем, что `UserResponse` содержит роли, а в асинхронной сессии SQLAlchemy их
ленивая загрузка после запроса падает с ошибкой.

- `app/api/users.py`: `GET /api/admin/users` и `GET /api/admin/users/{id}`
  загружают роли сразу (`selectinload(User.roles)`).
- `app/services/avatars.py`, `replace_avatar`: та же загрузка ролей в запросе
  `SELECT … FOR UPDATE`.
- `app/schemas/auth.py`: собственная копия `UserResponse` удалена. Ответы
  `/api/auth/*` используют ту же схему, что и `/api/users`
  (`app/schemas/user.py`), поэтому две копии контракта больше не расходятся.

## Тесты

| Файл | Что добавлено |
| --- | --- |
| `tests/security/test_access_matrix.py` (новый) | Матрица доступа: 401 для анонима, 403 для чужой роли, IDOR между студентами А и Б и между event-admin, WebSocket без входа |
| `tests/security/test_hardening.py` (новый) | Регрессии SEC-06, SEC-08, SEC-11, SEC-14, SEC-15 |
| `tests/test_login_limiter.py` (новый) | SEC-02: 429 после 5 неудач, `Retry-After`, сброс после успеха, неизвестный email, ограничение памяти |
| `tests/test_groups.py` | SEC-04: ссылка-приглашение видна только участникам и администратору |
| `tests/test_auth.py`, `tests/test_telegram_groups.py` | Поправлены под `iss` и скрытие ссылки |
| `tests/conftest.py` | Сброс счётчика входа между тестами |

## Скрипты и инфраструктура проверки

| Файл | Назначение |
| --- | --- |
| `scripts/security-check.sh` | Все проверки одной командой: стенд, curl-запросы к API, автотесты доступа, pip-audit, npm audit, Trivy, Gitleaks; сводка и код выхода |
| `scripts/zap-baseline.sh` | ZAP Baseline против своего стенда → `docs/security/zap-baseline.html` |
| `Makefile` | `make security`, `make security-report`, `make zap`, `make access-tests` |
| `deploy/docker-compose.yml` | Сервис `access-tests` (профиль `test`): автотесты в образе backend на отдельной базе `concerts_test` |
| `.github/PULL_REQUEST_TEMPLATE.md`, `frontend/.github/pull_request_template.md` | Блок «Безопасность» в шаблоне PR |
