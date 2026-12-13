# Отчёт 7-5. Проверка проекта по OWASP — ConcertMap

Репозитории:
[backend](https://github.com/Skir0/concert_map_backend) ·
[frontend](https://github.com/chupachupsy/concert_map_frontend).
Исправления backend — коммит
[`1fc4e82`](https://github.com/Skir0/concert_map_backend/commit/1fc4e821379fe3f044ebc5af93544a29c6878cfc).

## 1. Отчёт и матрица доступа

- Отчёт: [docs/security/owasp-review.md](https://github.com/Skir0/concert_map_backend/blob/main/docs/security/owasp-review.md)
- Матрица доступа: [docs/security/access-matrix.md](https://github.com/Skir0/concert_map_backend/blob/main/docs/security/access-matrix.md)

## 2. Автотесты доступа и скрипт проверки

- Автотесты доступа (166 тестов, по тесту на каждую клетку «нет» матрицы и IDOR
  «студент Б → объекты студента А»):
  [tests/security/](https://github.com/Skir0/concert_map_backend/tree/main/tests/security)
- Запуск тестов в Compose — сервис `access-tests` с профилем `test`:
  [deploy/docker-compose.yml](https://github.com/Skir0/concert_map_backend/blob/main/deploy/docker-compose.yml)
- Скрипт проверки (стенд, запросы к API, автотесты, pip-audit, npm audit, Trivy,
  Gitleaks): [scripts/security-check.sh](https://github.com/Skir0/concert_map_backend/blob/main/scripts/security-check.sh);
  запуск — `make security-report`

## 3. Запуск скрипта проверки

CI в проекте нет, поэтому приложен вывод локального запуска от 13.12.2026
(`РЕЗУЛЬТАТ: ПРОЙДЕНО`):
[docs/security/security-check.txt](https://github.com/Skir0/concert_map_backend/blob/main/docs/security/security-check.txt)

## 4. Отчёт ZAP

- Отчёт ZAP Baseline (FAIL 0, WARN 5, PASS 63):
  [docs/security/zap-baseline.html](https://github.com/Skir0/concert_map_backend/blob/main/docs/security/zap-baseline.html)
- Разбор каждого предупреждения:
  [owasp-review.md, раздел 8](https://github.com/Skir0/concert_map_backend/blob/main/docs/security/owasp-review.md#8-разбор-zap-baseline)

Мобильного приложения нет, MobSF не применяется.

## 5. Замечания с важностью

- Полный список (23 замечания):
  [owasp-review.md, раздел 7](https://github.com/Skir0/concert_map_backend/blob/main/docs/security/owasp-review.md#7-замечания)
- Реестр рисков:
  [docs/security/risk-register.md](https://github.com/Skir0/concert_map_backend/blob/main/docs/security/risk-register.md)
- Изменения кода по каждому замечанию:
  [docs/security/code-changes.md](https://github.com/Skir0/concert_map_backend/blob/main/docs/security/code-changes.md)

Исправления backend — [`1fc4e82`](https://github.com/Skir0/concert_map_backend/commit/1fc4e821379fe3f044ebc5af93544a29c6878cfc);
исправления frontend — в репозитории
[concert_map_frontend](https://github.com/chupachupsy/concert_map_frontend).

| ID | Важность | Замечание | Решение |
| --- | --- | --- | --- |
| SEC-01 | Критичное | Демо-аккаунт администратора с паролем из документации на любом стенде | Исправлено: [`1fc4e82`](https://github.com/Skir0/concert_map_backend/commit/1fc4e821379fe3f044ebc5af93544a29c6878cfc) |
| SEC-20 | Критичное | Уязвимые dev-зависимости frontend (npm audit) | Исправлено во frontend (`package.json`, `package-lock.json`) |
| SEC-21 | Критичное | Уязвимости CRITICAL/HIGH в Docker-образах (Trivy) | Исправлено: [`1fc4e82`](https://github.com/Skir0/concert_map_backend/commit/1fc4e821379fe3f044ebc5af93544a29c6878cfc), frontend `Dockerfile` |
| SEC-02 | Высокое | Перебор паролей не ограничен | Исправлено: [`1fc4e82`](https://github.com/Skir0/concert_map_backend/commit/1fc4e821379fe3f044ebc5af93544a29c6878cfc) |
| SEC-03 | Высокое | Порт PostgreSQL открыт на всех интерфейсах | Исправлено: [`1fc4e82`](https://github.com/Skir0/concert_map_backend/commit/1fc4e821379fe3f044ebc5af93544a29c6878cfc) |
| SEC-04 | Высокое | Ссылка-приглашение в Telegram-группу доступна анониму | Исправлено: [`1fc4e82`](https://github.com/Skir0/concert_map_backend/commit/1fc4e821379fe3f044ebc5af93544a29c6878cfc), frontend `VenueSidebar.tsx` |
| SEC-23 | Высокое | Ответы 500 на корректные запросы (найдено автотестами) | Исправлено: [`1fc4e82`](https://github.com/Skir0/concert_map_backend/commit/1fc4e821379fe3f044ebc5af93544a29c6878cfc) |
| SEC-06 | Среднее | Выход не отзывал токен, нет токена обновления | Частично исправлено; остаток — [реестр рисков, R-SEC-06](https://github.com/Skir0/concert_map_backend/blob/main/docs/security/risk-register.md) |
| SEC-08 | Среднее | Документация API открыта на стенде выпуска | Исправлено: [`1fc4e82`](https://github.com/Skir0/concert_map_backend/commit/1fc4e821379fe3f044ebc5af93544a29c6878cfc) |
| SEC-09 | Среднее | Нет заголовков безопасности и CSP в nginx | Частично исправлено во frontend (`nginx.conf`); полная CSP — задача в бэклоге |
| SEC-05, SEC-07, SEC-10, SEC-12 | Среднее | Пароль БД в истории Git, нет lock-файла, WebSocket не проверяет `Origin`, нет CI | Задачи в бэклоге со сроками — [реестр рисков, «Открытые замечания»](https://github.com/Skir0/concert_map_backend/blob/main/docs/security/risk-register.md#открытые-замечания-задачи-в-бэклоге) |
| SEC-13, SEC-14, SEC-15 | Низкое | Неполный контракт API, нет `iss` в JWT, отказы 403 без контекста в журнале | Исправлено: [`1fc4e82`](https://github.com/Skir0/concert_map_backend/commit/1fc4e821379fe3f044ebc5af93544a29c6878cfc) |
| SEC-11, SEC-17, SEC-18 | Низкое | Нет лимита выдачи событий по умолчанию, backend от root, запасной ключ шифрования | Задачи в бэклоге со сроками |
| SEC-16, SEC-19, SEC-22 | Низкое | Регистрация раскрывает занятый email, лимит входа в памяти процесса, публичный ключ карт в истории frontend | Приняты: [реестр рисков](https://github.com/Skir0/concert_map_backend/blob/main/docs/security/risk-register.md) |

## 6. Шаблон pull request с блоком «Безопасность»

- backend: [.github/PULL_REQUEST_TEMPLATE.md](https://github.com/Skir0/concert_map_backend/blob/main/.github/PULL_REQUEST_TEMPLATE.md)
- frontend: [.github/pull_request_template.md](https://github.com/chupachupsy/concert_map_frontend/blob/main/.github/pull_request_template.md)

## Как повторить проверку

```bash
git clone https://github.com/Skir0/concert_map_backend.git
git clone https://github.com/chupachupsy/concert_map_frontend.git
cd concert_map_backend
cp deploy/.env.example deploy/.env   # заполнить секреты
make security-report                 # все проверки, вывод в docs/security/security-check.txt
make zap                             # ZAP Baseline против своего стенда
```
