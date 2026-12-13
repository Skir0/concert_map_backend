.PHONY: security security-report zap access-tests

# Все проверки безопасности одной командой (docs/security/owasp-review.md)
security:
	./scripts/security-check.sh

# То же, с сохранением вывода в docs/security/security-check.txt
security-report:
	./scripts/security-check.sh --save

# ZAP Baseline против своего стенда, отчёт docs/security/zap-baseline.html
zap:
	./scripts/zap-baseline.sh

# Только автотесты доступа (docs/security/access-matrix.md)
access-tests:
	docker compose -f deploy/docker-compose.yml up -d --wait postgres
	docker compose -f deploy/docker-compose.yml exec -T postgres sh -c 'createdb -U "$$POSTGRES_USER" concerts_test 2>/dev/null || true'
	docker compose -f deploy/docker-compose.yml --profile test run --rm access-tests
