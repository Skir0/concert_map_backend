# Гайд по защите проекта ConcertMap

Табло оценок («ЗащитаПроекта») оценивает 20 критериев в трёх блоках: BackEnd (1–7), FrontEnd (8–13), Other (14–20), плюс аддоны. Для каждого критерия ниже:

- **Что сказать** — одна фраза для комиссии.
- **Код** — где это реализовано. Пути backend указаны от корня этого репозитория, `FE:` — от `../concert_map_frontend`, `BOT:` — от `../concert_map_telegram_bot`.
- **Показать** — действия, которые нужно выполнить на экране.
- **Риск** — что слабое и как о нём честно сказать.

## Подготовка стенда (за 15 минут до защиты)

```bash
cd deploy
# в deploy/.env: ENABLE_API_DOCS=true и SEED_TEST_USERS=true (демо-аккаунты *@example.com)
docker compose --env-file .env up --build -d
curl -s localhost:8000/api/health        # backend жив
```

| Что | Адрес |
| --- | --- |
| Приложение (frontend) | `http://localhost:8080` |
| Swagger | `http://localhost:8000/docs` (порт 8000, не 8080) |
| Логи | `log/log.txt` |

Демо-аккаунты создаёт `scripts/seed_test_users.py` (описание ролей в шапке файла). Для показа регистрации нужен настоящий Gmail-адрес и рабочий SMTP, иначе письмо не уйдёт. Заранее проверьте это на своём ящике. Отдельно подготовьте уже подтверждённые аккаунты `user` и `admin`.

Перед защитой выполните `make test` и `cd ../concert_map_frontend && npm test`. Так вы убедитесь, что всё зелёное.

---

## BackEnd

### 1. Swagger

**Что сказать:** документация API генерируется из кода (FastAPI) и совпадает с контрактом `api/openapi.yaml`. На проде она выключена флагом.

**Код**
- `app/main.py:72-74` — `docs_url`, `redoc_url`, `openapi_url` включаются только при `settings.enable_api_docs`.
- `app/core/config.py:21` — флаг `enable_api_docs` (по умолчанию `False`).
- `api/openapi.yaml` — контракт, 4817 строк, генерируется из `app.openapi()`.
- Проверка соответствия — `CONTRIBUTING.md`, пункт про контракт.

**Показать**
1. Открыть `http://localhost:8000/docs`, развернуть теги `auth`, `events`, `search`, `support`.
2. Выполнить `GET /api/events` через «Try it out».
3. Показать `GET /api/auth/me` без cookie: ответ 401.
4. Сказать, что при `ENABLE_API_DOCS=false` страница даёт 404.

**Риск:** запросы с авторизацией нужно сначала выполнить логином в том же браузере (JWT лежит в HttpOnly-cookie).

### 2. JWT, регистрация и подтверждение email

**Что сказать:** вход идёт через JWT в HttpOnly-cookie. Сессию можно отозвать, потому что токен хранит `auth_version`. Без подтверждённого email войти нельзя.

**Код**
- `app/api/auth.py:22` — `POST /api/auth/register`.
- `app/api/auth.py:41` — `GET /api/auth/verify-email`.
- `app/api/auth.py:60` — `POST /api/auth/login`; cookie выставляется на `:69-73` с `httponly=True`.
- `app/services/auth.py:34` — `create_access_token`; `:50` — `register_user`; `:81` — `authenticate_user`.
- `app/services/email_verification.py:36` — письмо со ссылкой на 1 час; `:15` — отправка по SMTP.
- `app/core/dependencies.py:21` — `get_current_user`. Требует `virify` (`:72`) и совпадения `auth_version` (`:75-76`).
- `app/core/dependencies.py:131` — `require_any_role`; `:96` — `user_can_manage_event`. Это RBAC: `user`, `event-admin`, `admin`.
- `app/services/login_limiter.py:47,60` — ограничение попыток входа (используется в `auth.py:30-33`).
- Смена email и пароля с подтверждением по почте: `app/api/account_changes.py`.
- Тесты: `tests/test_auth.py`, `tests/test_auth_service.py`, `tests/test_email_verification.py`, `tests/test_login_limiter.py`, `tests/test_account_changes.py`.

**Показать**
1. В UI нажать иконку профиля и выбрать «Регистрация». Заполнить форму со своим Gmail и отправить: появится тост «Подтвердите email».
2. Попробовать войти до подтверждения: вход отклоняется.
3. Открыть письмо и перейти по ссылке, затем войти.
4. В DevTools → Application → Cookies показать `users_access_token` с флагом HttpOnly.
5. Показать в профиле смену email или пароля (письмо с подтверждением).

**Риск:** в таблице оценок у этого критерия есть неполные баллы (0,8). Вероятно, комиссия спрашивает про повторную отправку письма. В UI есть подсказка (`FE: src/components/auth/LoginModal.tsx:149`), отдельной кнопки нет, повторная регистрация с теми же данными шлёт письмо заново.

### 3. SonarLint и Checkstyle

**Что сказать:** это Python-проект, Checkstyle относится к Java. Статический анализ реализован иначе.

**Код**
- `FE: eslint.config.js` + `FE: package.json` (`npm run lint`, `npm run format`) — ESLint (typescript-eslint, react-hooks) и Prettier.
- Backend: ruff — правила `E`, `W`, `F` (pyflakes), `B` (bugbear) в `pyproject.toml`; запуск `make lint` (ruff + `compileall`). Версия закреплена в `requirements.txt`.
- Безопасность и зависимости: `scripts/security-check.sh` (pip-audit, npm audit, Trivy, Gitleaks); вызывается через `make security`.

**Показать:** запустить `make lint` в backend (`All checks passed!`) и `cd ../concert_map_frontend && npm run lint`. Затем показать `pyproject.toml` и вывод `make security` (или готовый `docs/security/security-check.txt`).

**Риск:** SonarLint и Checkstyle как инструменты не используются (Checkstyle — для Java). Если спросят, ответ: ruff и ESLint решают ту же задачу для Python и TypeScript. Автоформатера в backend нет, правило длины строки (E501) отключено.

### 4. Логи и тесты (backend)

**Что сказать:** логи пишутся в ротируемый файл без секретов. Автотесты прогоняются на реальном PostgreSQL.

**Код**
- `app/core/logging.py:1-27` — `log/log.txt`, до пяти архивов по 1 МиБ (`RotatingFileHandler`).
- `app/main.py:124-148` — middleware логирует метод, путь, статус и время. Не пишет query, body, cookie и токены. Уровень зависит от статуса (INFO, WARNING, ERROR).
- Тесты логов: `tests/test_logging.py` (секреты не попадают в лог, ошибки логируются).
- Тесты: `tests/` (208 тестовых функций), `tests/moderation/`, `tests/security/test_access_matrix.py` (матрица доступа), `tests/security/test_hardening.py`.
- Запуск: `Makefile` — `make test` (на БД `concerts_test`), `make access-tests`.

**Показать**
1. `tail -f log/log.txt`, сделать пару действий в UI: видны строки `GET /api/events status=200`.
2. Сделать запрос с неверным паролем: в логе WARNING 401 без пароля.
3. Запустить `make test` и показать зелёный итог.

### 5. Поиск и фильтрация данных

**Что сказать:** полнотекстовый поиск на PostgreSQL (`tsvector`, русская конфигурация, ранжирование) плюс фильтры по городу, датам, исполнителю и месту.

**Код**
- `app/api/search.py:14` — `GET /api/search`.
- `app/services/search.py:9` — `search`; `:39` — `ts_rank`; `:57` — `plainto_tsquery('russian', :q)`.
- `migrations/versions/91f2a3b4c5d6_add_full_text_search.py:19` — вычисляемая колонка `search_vector`.
- `app/api/events.py:191` — `GET /api/events` с фильтрами; `:112` — `/cities`; `:127` — `/upcoming`.
- Разбор дат и валидация диапазона: `app/api/events.py:81-100`.
- Описание параметров: `README.md`, раздел «Полнотекстовый поиск» (строка 331).
- Frontend: `FE: src/lib/searchApi.ts`, `FE: src/pages/MapPage.tsx` (загрузка с debounce 250 мс), `FE: src/components/layout/AppShell.tsx` (поле поиска, город, календарь дат).
- Тесты: `tests/test_search.py`, `tests/test_event_filters.py`, `tests/test_event_dates.py`.

**Показать**
1. Ввести название или артиста в поиск над картой: маркеры на карте сокращаются.
2. Выбрать город в выпадающем списке.
3. Нажать «ДАТА», задать период (ввод цифрами или календарь).
4. В Swagger вызвать `GET /api/search?q=...&type=event` и показать поле ранжирования.

**Риск:** в таблице оценок 0,5 у части команды. Скорее всего, спрашивают про отдельный текст новости: в поиск по новостям входит только заголовок (см. README).

### 6. Чат (backend и frontend)

**Что сказать:** чат поддержки работает в реальном времени по WebSocket. Тексты сообщений шифруются в базе.

**Код**
- `app/api/support.py:61-131` — REST: создание и список чатов, сообщения, закрытие, отметка о прочтении.
- `app/api/support_ws.py:96` — WebSocket `/ws/support` (`app/main.py:204`); менеджер подключений `:36-62`.
- `app/services/support_crypto.py:42,53` — шифрование и расшифровка тела сообщения (ключ `SUPPORT_MESSAGE_ENCRYPTION_KEY`).
- `app/services/support.py` — бизнес-логика.
- Документация: `docs/support.md`.
- Frontend: `FE: src/components/support/SupportWidget.tsx`, `FE: src/contexts/SupportContext.tsx`, `FE: src/lib/supportSocket.ts:12-21`, `FE: src/lib/supportApi.ts`.
- Админская сторона: вкладка «Поддержка» в `FE: src/components/layout/AdminPanelContent.tsx:212`.
- Тесты: `tests/test_support.py`, `FE: tests/Support.test.tsx`, `FE: tests/supportApi.test.ts`.

**Показать** (два окна браузера: пользователь и админ)
1. Пользователь: профиль → открыть чат поддержки → написать сообщение.
2. Админ: кнопка «А» → вкладка «Поддержка» → открыть чат: сообщение пришло без перезагрузки.
3. Ответить админом: оно появилось у пользователя сразу.
4. Админ закрывает чат. Показать в БД, что `body` хранится шифртекстом (если спросят).

**Риск:** WebSocket-менеджер хранится в памяти процесса, приложение рассчитано на один воркер (`CLAUDE.md`).

### 7. Readme (backend)

**Код:** `README.md` (397 строк): быстрый старт, список реализованного, структура репозитория, разработка без Docker, документация, команда (`:181`), роли и права, полнотекстовый поиск.

**Показать:** открыть `README.md` на GitHub и пройти по разделам «Быстрый старт», «Что реализовано», «Документация». Дополнительно показать `docs/README.md` (оглавление всей документации).

---

## FrontEnd

### 8. UI в Figma или другом прототипе

**Код и материалы**
- `FE: README.md:174-176` — ссылка на Figma-прототип.
- `FE: docs/design/language-selector.svg` и `FE: docs/design/language-selector.md` — макет переключателя языка для широкого и мобильного экранов.

**Показать:** открыть Figma-ссылку, затем реальный UI и сравнить экраны.

**Риск:** ссылка в README ведёт на файл «Untitled». **Перед защитой откройте её и убедитесь, что доступ открыт** (в таблице у критерия есть 0,0 — вероятно, из-за недоступного прототипа). Макет языкового переключателя в репозитории есть как запасной вариант.

### 9. Адаптивный дизайн (web и mobile)

**Что сказать:** интерфейс перестраивается под узкие экраны: боковые панели, админка и фильтры.

**Код**
- Брейкпоинт `$bp-mobile: 768px` — `FE: src/styles/variables.scss:81`.
- `FE: src/components/layout/AppShell.module.scss:732,990` — поиск, фильтры и тулбар в мобильном виде (поиск переносится на несколько строк, сайдбар получает подложку-backdrop).
- Также: `AdminPanelContent.module.scss:589`, `ProposalPanel.module.scss:455,479` (отдельно для экранов до 380px), `SupportWidget.module.scss:164`, `RejectSubmissionDialog.module.scss:193`.
- Панели не перекрывают друг друга: `FE: AppShell.tsx` (высота сайдбаров считается от высоты админки через `--admin-offset`; админка сжимается до `ADMIN_PANEL_COMPACT_HEIGHT` при показе события и открытии профиля), `FE: src/pages/MapPage.tsx`.
- Тест: `FE: tests/App.test.tsx`.

**Показать**
1. DevTools → режим устройства (iPhone) и ширина 375px.
2. Показать поиск, фильтры, открытие панели события и профиля.
3. Вернуться на десктоп. Открыть админку, выбрать событие во вкладке «События»: кнопка-локатор сжимает админку, панель события слева видна целиком.

### 10. Validation

**Что сказать:** валидация двойная: на клиенте (обязательные поля, формат) и на сервере (Pydantic с запретом лишних полей).

**Код**
- Backend: `extra="forbid"` в 27 DTO (`app/schemas/`), `EmailStr`, `Field(min_length/max_length)` в `app/schemas/account_changes.py:1-24`, `app/schemas/admin.py:12`, `app/schemas/auth.py`.
- Очистка текста и проверка URL в предложениях событий: `app/schemas/event_submission.py:32-42`, `app/core/text.py`.
- Frontend: `FE: src/components/auth/LoginModal.tsx:37-58` — обязательные поля, возраст > 0, только Google email (`isGoogleEmail`); ошибки через `notifyError`.
- Предложение события и выбор точки на карте: `FE: src/components/layout/ProposalPanel.tsx:263-327`.
- Поле дат: ввод только цифр с маской и проверкой существующей даты (`FE: AppShell.tsx`, `parseDateDigits`).
- Тосты ошибок: `FE: src/lib/errorToasts.ts`; тест `FE: tests/ErrorToasts.test.tsx`.
- Защита от массового присвоения проверяется скриптом: `scripts/security-check.sh:122`.

**Показать**
1. Регистрация с пустыми полями: ошибка «Все поля обязательны».
2. Регистрация с адресом не на Gmail: ошибка про Google email.
3. В Swagger отправить `POST /api/auth/register` с лишним полем `"roles":["admin"]`: ответ 422, роль не присваивается.
4. В календаре фильтров ввести несуществующую дату (например, 31.02.2026): значение не принимается.

### 11. I18n (мультиязычность)

**Что сказать:** три языка (RU, BE, EN). Выбор сохраняется в браузере и на сервере.

**Код**
- `FE: src/contexts/LanguageContext.tsx:12` — типы языков; `:15` и `:378` — словари EN и BE; `:770` — `translateText`; `:777` — `LanguageProvider`; `:798,831` — синхронизация с `/api/preferences/language`.
- `FE: src/components/layout/LanguageSelector.tsx` — переключатель.
- Backend: `app/api/language_preferences.py`, `app/services/language_preference.py`; cookie `lang` (HttpOnly, SameSite=Lax, год).
- Трассируемость и сравнение вариантов хранения: `docs/requirements/traceability.md` (раздел «Дизайн и хранение языка»).
- Тесты: `tests/test_language_preferences.py`, `FE: tests/LanguageContext.test.tsx`.

**Показать:** переключить язык на EN, затем на BE: меняются поиск, кнопки, панели (названия событий не переводятся, это внешний контент). Перезагрузить страницу: язык сохранился.

### 12. Логи и тесты (frontend)

**Код**
- Логгер с уровнями и `VITE_LOG_LEVEL`: `FE: src/lib/logger.ts`; тест `FE: tests/logger.test.ts`.
- Тесты (vitest, 79 штук): `FE: tests/` — `App`, `UserSidebar`, `VenueSidebar`, `ProposalPanel`, `NotificationPanel`, `Support`, `LanguageContext`, `ErrorToasts`, API-клиенты (`authApi`, `eventsApi`, `groupsApi`, `searchApi`, `supportApi`).
- Запуск: `npm test` (`FE: package.json`), покрытие: `npm run test:coverage`.

**Показать:** `cd ../concert_map_frontend && npm test` — зелёные 79 тестов.

### 13. Readme (frontend)

**Код:** `FE: README.md` — быстрый старт, запуск в Docker (`:40`), что реализовано (`:98`), структура, команды, переменные окружения, API и авторизация (`:160`), прототипы (`:174`), команда (`:185`).

**Показать:** открыть README и пройти по разделам.

---

## Other

### 14. ТЗ и руководство пользователя

**Материалы**
- Руководство пользователя: `docs/ConcertMap_Руководство_пользователя.docx`.
- Устав проекта и план управления рисками: `docs/storage/project-charter.pdf`, `docs/storage/risk-management-plan.docx`.
- Продуктовые состав и демонстрации по релизам: `docs/release-plan.md`.

**Риск:** отдельного файла «Техническое задание» в репозитории нет. Устав проекта (`project-charter.pdf`) и план релизов частично его заменяют, но уточните у команды, есть ли ТЗ в общем хранилище.

### 15. Соответствие требованиям (матрица трассируемости)

**Код/документы:** `docs/requirements/traceability.md` — таблица «возможность → HTTP → код → тесты» для всех функций (регистрация, события, синхронизация, группы, профиль, модерация, новости, поддержка, язык). Матрица доступа по ролям: `docs/security/access-matrix.md` (91 операция).

**Показать:** открыть `traceability.md`, выбрать одну строку (например, «Создание группы») и пройти по цепочке: эндпоинт → файл → тест → демонстрация в UI.

### 16. Документация (ADR, C4, UML)

**Материалы**
- ADR: `docs/adr/ADR-0001-technology-stack.md`, `ADR-0002-modular-monolith.md`, `ADR-0003-timepad-api-integration.md`.
- C4 (уровни 1–2): `docs/c4/c4-context.svg`, `docs/c4/c4-container.svg` (исходники `.puml`).
- UML: `docs/uml/use-cases.svg` (варианты использования), `docs/uml/er-diagram.svg` и `schema.svg` (схема БД).
- Дополнительно: `docs/database.md`, `ConcertMap-diagram.drawio`.

**Риск:** нет диаграмм последовательностей и компонентов (C4 уровня 3). Если спросят, ответ: уровни 1–2 достаточны для монолита (ADR-0002).

### 17. График релизов и релизные ветки

**Что сказать:** релизы 0.2, 0.4, 0.6, 0.8 и 1.0 идут по календарю; у каждого есть ветка `release/0.N` и теги `rc` и финальный.

**Материалы**
- `docs/release-plan.md` и `FE: release-plan.md` — календарь: заморозки и даты выпуска, состав, демонстрационные сценарии, критерии выпуска. Релиз 1.0: заморозка 22.12, выпуск 25.12, защита 29.12.
- Ветки: `git branch -a` (`release/0.2` … `release/1.0`).
- Теги: `git tag` (`v0.2.0`, `v0.2.0-rc.1` … `v1.0.0`).
- Правила веток и коммитов: `CONTRIBUTING.md`; журнал изменений: `CHANGELOG.md`.

**Показать:** в терминале `git tag` и `git branch -a`, затем открыть календарь в `release-plan.md`.

**Риск:** `v1.0.0` тег уже существует, а заморозка 1.0 по плану 22.12 (сегодня 18.12). Убедитесь, что тег и ветка отражают то, что вы реально покажете.

### 18. Docker и развёртывание на другой машине

**Что сказать:** весь проект (PostgreSQL, backend, frontend, Telegram-бот) поднимается одной командой на чистой машине.

**Код**
- `deploy/docker-compose.yml` — сервисы `postgres`, `backend`, `frontend`, `telegram_bot`, `access-tests`; healthcheck backend (`/api/health`).
- `Dockerfile` (backend), `FE: Dockerfile` + `FE: nginx.conf` (frontend), `BOT: Dockerfile`.
- `deploy/.env.example` — шаблон переменных окружения.
- `docs/deployment.md` — пошаговая инструкция и диагностика.

**Показать:** `cd deploy && docker compose up --build -d`, затем `docker ps` (все контейнеры healthy) и открыть `localhost:8080`.

**Риск:** три репозитория должны лежать в одной папке рядом, иначе compose не соберёт frontend и бота. Для бота нужна одноразовая авторизация Telethon (`BOT: README.md`).

### 19. OWASP (!!!)

**Что сказать:** проверка по OWASP Top 10:2025 и OWASP API Security Top 10:2023 повторяема одной командой. Все критичные и высокие замечания исправлены и закреплены тестами.

**Материалы**
- Отчёт: `docs/security/owasp-review.md` (итог — раздел 2; STRIDE — раздел 11; принятые риски — раздел 10).
- Матрица доступа: `docs/security/access-matrix.md`; тесты: `tests/security/test_access_matrix.py`, `tests/security/test_hardening.py`.
- Скрипт: `scripts/security-check.sh` (`make security`, вывод в `docs/security/security-check.txt`).
- ZAP: `make zap`, отчёт `docs/security/zap-baseline.html`.
- Реестр рисков: `docs/security/risk-register.md`; исправления: `docs/security/code-changes.md`.
- Меры в коде: HttpOnly-cookie и отзыв сессий (`auth_version`), лимитер входа, проверка ролей и владения (`require_any_role` + `user_can_manage_event`), шифрование чата, аудит админ-действий (`AdminAuditLog`), демо-аккаунты отключены по умолчанию (`SEED_TEST_USERS=false`), `/docs` выключен по умолчанию.

**Показать**
1. Открыть `owasp-review.md`, раздел «Итог»: таблица по категориям.
2. Запустить `make access-tests` (или показать результат).
3. В Swagger (или curl) вызвать админский эндпоинт обычным пользователем: ответ 403; без входа: 401.
4. Показать `docs/security/zap-baseline.html`.

**Риск:** в отчёте стоят заглушки «_ФИО_» в шапке (`owasp-review.md`, поле «Кто проверял»). **Заполните их до защиты.**

### 20. Презентация и видео

**Что есть:** ничего в репозитории.

**Что подготовить:** слайды (проблема, пользователи, архитектура C4, демонстрация, безопасность, результаты) и запись экрана на 3–5 минут по сценарию ниже.

---

## Аддоны

| Аддон | Что показать | Код |
| --- | --- | --- |
| **Telegram-бот** | Создание группы по концерту: кнопка «Создать группу» в панели события, затем ссылка на Telegram-группу | `app/services/telegram_groups.py` (backend вызывает бота), `app/api/groups.py`; `BOT: app/services/telegram_group_service.py`, `BOT: app/services/group_http_service.py`; тесты `tests/test_telegram_groups.py`, `BOT: tests/test_telegram_group_service.py` |
| **Модерация через бота** | Бот получает заявки на события и одобряет или отклоняет их | `app/api/telegram_moderation.py` (`/api/internal/telegram/...`), `BOT: app/services/telegram_moderation_service.py` |
| **ML / автопоиск событий** | Бот находит и отслеживает посты в соцсетях | `BOT: app/services/social_discovery_service.py`, `social_monitor_service.py`, `social_post_service.py`; тесты `BOT: tests/test_social_*.py`. Уточните у автора бота, что именно считается ML |
| **Google+** | Регистрация только с Google email и подтверждение через Gmail SMTP | `FE: LoginModal.tsx:52` (`isGoogleEmail`), `app/services/email_verification.py:20` (`smtp.gmail.com`). Это не OAuth. Если «Google+» в таблице означает вход через Google, этого нет |
| **Уведомления** | Колокольчик: «Новости» (общие и по моим событиям) | `FE: src/components/layout/NotificationPanel.tsx`, `app/api/news.py`; WebSocket `app/api/notifications_ws.py` (`/ws/notifications`, `app/main.py:209`). Frontend сейчас берёт новости по REST, а не по WebSocket: не говорите «пуш в реальном времени» без проверки |

---

## Команды проверки: что и где запускать

Три репозитория лежат рядом. `BE` — `concert_map_backend`, `FE` — `concert_map_frontend`, `BOT` — `concert_map_telegram_bot`. Все команды запускаются из корня указанного репозитория, если не сказано иное. Для Python-команд сначала активируйте окружение: `source .venv/bin/activate`.

| Критерий | Где | Команда | Ожидаемый результат |
| --- | --- | --- | --- |
| 3. Линтер backend | BE | `make lint` | `All checks passed!` (ruff) и `compileall` без ошибок |
| 3. Линтер frontend | FE | `npm run lint` | `0 errors` (5 предупреждений `react-refresh` — не ошибки) |
| 3. Сборка и типы frontend | FE | `npm run build` | `tsc -b` и `vite build` без ошибок |
| 4. Тесты backend (полные) | BE | `make test` | все тесты зелёные; нужен Docker, поднимает PostgreSQL и базу `concerts_test` |
| 4. Тесты backend (быстро) | BE | `TEST_DATABASE_URL= python -m pytest -q` | тесты без PostgreSQL проходят, остальные пропущены (`skipped`) |
| 4. Один файл тестов | BE | `python -m pytest tests/test_auth.py -q` | зелёный файл |
| 4. Логи | BE | `tail -f log/log.txt` | строки вида `GET /api/events status=200`, без паролей и токенов |
| 12. Тесты frontend | FE | `npm test` | 79 тестов зелёные |
| 12. Покрытие frontend | FE | `npm run test:coverage` | отчёт о покрытии |
| 19. Тесты доступа (401/403) | BE | `make access-tests` | все клетки матрицы доступа проверены; нужен Docker |
| 19. Весь набор проверок безопасности | BE | `make security` | `РЕЗУЛЬТАТ: ПРОЙДЕНО`; поднимает стенд, нужны Docker, pip-audit, npm audit, Trivy, Gitleaks |
| 19. То же с сохранением вывода | BE | `make security-report` | вывод в `docs/security/security-check.txt` |
| 19. ZAP Baseline | BE | `make zap` | отчёт `docs/security/zap-baseline.html`, 0 FAIL; запускать отдельно |
| 18. Полный стенд | BE | `cd deploy && docker compose up --build -d` | `docker ps`: postgres, backend, frontend, telegram_bot запущены |
| 18. Backend жив | любое | `curl -s localhost:8000/api/health` | ответ 200 |
| 1. Swagger | браузер | `http://localhost:8000/docs` | страница Swagger (нужен `ENABLE_API_DOCS=true` в `deploy/.env` и перезапуск backend) |
| 2. Миграции БД | BE | `alembic heads` | одна голова; для `alembic upgrade head` нужен `ALEMBIC_DATABASE_URL` |
| 17. Релизные ветки и теги | BE или FE | `git branch -a` и `git tag` | `release/0.2` … `release/1.0`, теги `v0.2.0` … `v1.0.0` |

Для защиты достаточно трёх быстрых команд, которые не требуют Docker: `make lint` (BE), `TEST_DATABASE_URL= python -m pytest -q` (BE), `npm test` (FE). Остальные заранее прогоните и держите вывод наготове: они долгие, `make security` и `make zap` занимают несколько минут.

Если `make test` или `make access-tests` не стартуют, проверьте, что запущен Docker и что в корневом `.env` хосты БД указывают на `localhost`, а не на `postgres`.

---

## Сценарий демонстрации (≈10 минут)

1. **Гость.** Открыть карту: маркеры, поиск, город, даты (критерии 5, 9, 10).
2. **Язык.** Переключить RU → EN → BE (11).
3. **Регистрация.** Форма, валидация, письмо, подтверждение, вход; показать cookie (2).
4. **Событие.** Нажать маркер, открыть панель, подписаться, создать группу (Telegram-бот, аддон).
5. **Профиль.** «Мои события»: кнопка «Показать на карте»; предложить событие (10).
6. **Новости.** Колокольчик: общая лента и «мои» (аддон «Уведомления»).
7. **Чат.** Сообщение в поддержку и ответ админа во втором окне (6).
8. **Админка.** Кнопка «А»: события, предложения (одобрить), пользователи, группы; проверить, что панели не перекрываются (9).
9. **Swagger и логи.** `/docs`, `tail -f log/log.txt` (1, 4).
10. **Безопасность и тесты.** 401/403 на защищённых эндпоинтах, `make test`, `npm test`, отчёт OWASP (4, 12, 19).
11. **Документация и релизы.** README, ADR, C4, UML, `git tag` (7, 13, 15, 16, 17).

## Что починить до защиты (чек-лист)

- [x] Backend: подключён ruff (`make lint`, критерий 3). Перед защитой прогнать ещё раз.
- [ ] Figma-ссылка в `FE: README.md:176` ведёт на «Untitled»: проверить доступ (критерий 8).
- [ ] `docs/security/owasp-review.md`: заменить заглушки «_ФИО_» (критерий 19).
- [ ] ТЗ как отдельный документ не найдено (критерий 14).
- [ ] Презентация и видео (критерий 20).
- [ ] Проверить рабочий SMTP и реальный Gmail для демонстрации регистрации (критерий 2).
- [ ] Не включать `ENABLE_API_DOCS=true` и `SEED_TEST_USERS=true` на стенде, который показывается как «продовый» (критерий 19).
