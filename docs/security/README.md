# Безопасность ConcertMap: проверка по OWASP (отчёт 7-5)

Проверка выпуска 1.0 по OWASP Top 10:2025 и OWASP API Security Top 10:2023:
что проверено, как, что найдено и что с этим сделано.

**Итог: открытых критичных и высоких замечаний нет; скрипт проверки — ПРОЙДЕНО
(10 из 10 шагов), ZAP Baseline — 0 FAIL.** Подробности —
[owasp-review.md](owasp-review.md), раздел 2.

## Ответ на задание

| № | Что требуется | Где |
| --- | --- | --- |
| 1 | Отчёт и матрица доступа | [`owasp-review.md`](owasp-review.md), [`access-matrix.md`](access-matrix.md) |
| 2 | Автотесты доступа и скрипт проверки | [`tests/security/`](../../tests/security/) (сервис `access-tests` в [`deploy/docker-compose.yml`](../../deploy/docker-compose.yml)), [`scripts/security-check.sh`](../../scripts/security-check.sh) |
| 3 | Запуск скрипта проверки (CI нет) | [`security-check.txt`](security-check.txt) |
| 4 | Отчёт ZAP | [`zap-baseline.html`](zap-baseline.html), разбор — [раздел 8 отчёта](owasp-review.md#8-разбор-zap-baseline) |
| 5 | Замечания с важностью, PR и реестр рисков | [раздел 7 отчёта](owasp-review.md#7-замечания), [`risk-register.md`](risk-register.md), изменения кода — [`code-changes.md`](code-changes.md) |
| 6 | Шаблон PR с блоком «Безопасность» | backend: [`.github/PULL_REQUEST_TEMPLATE.md`](../../.github/PULL_REQUEST_TEMPLATE.md); frontend: `concert_map_frontend/.github/pull_request_template.md` |

## Как повторить проверку

```bash
cp deploy/.env.example deploy/.env   # один раз, заполнить секреты
make security-report                 # стенд + curl + автотесты + pip-audit + npm audit + Trivy + Gitleaks
make zap                             # ZAP Baseline против своего стенда → docs/security/zap-baseline.html
make access-tests                    # только автотесты доступа
```

Нужны только Docker и `curl`. Фронтенд ожидается рядом —
`../concert_map_frontend` (иначе задайте `FRONTEND_DIR`). Скрипт завершается
с кодом 1, если упал тест или найдена критичная или высокая уязвимость.

## Состав каталога

| Файл | Содержание |
| --- | --- |
| [`answer-7-5.md`](answer-7-5.md) | Ответ на задание со ссылками на GitHub (для сдачи) |
| [`owasp-review.md`](owasp-review.md) | Отчёт: шапка, итог, A01–A10, API1–API10, аутентификация, веб-клиент, замечания, ZAP, автоматические проверки, принятые риски, STRIDE |
| [`access-matrix.md`](access-matrix.md) | Матрица «операция × роль» с автотестом для каждой клетки |
| [`risk-register.md`](risk-register.md) | Принятые риски (P × I, меры, сроки) и открытые задачи |
| [`code-changes.md`](code-changes.md) | Изменения кода по каждому замечанию |
| [`security-check.txt`](security-check.txt) | Вывод `scripts/security-check.sh --save` от 13.12.2026 |
| [`zap-baseline.html`](zap-baseline.html), `zap-baseline.json` | Отчёт ZAP Baseline от 13.12.2026 |
