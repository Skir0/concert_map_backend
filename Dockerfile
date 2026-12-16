FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
# Install a current setuptools before the dependencies (CVE-2025-47273 is fixed
# in 78.1.1). The remaining Trivy finding for setuptools 70.3.0 comes from pip's
# vendored SBOM and is accepted in .trivyignore.yaml (SEC-21).
RUN pip install --no-cache-dir --upgrade "setuptools>=78.1.1" \
    && pip install --no-cache-dir -r requirements.txt

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
COPY scripts/seed_test_users.py ./scripts/seed_test_users.py
COPY scripts/reformat_event_addresses.py ./scripts/reformat_event_addresses.py

EXPOSE 8000

# Test users are created only when SEED_TEST_USERS=true (test environments).
CMD ["sh", "-c", "alembic upgrade head && python -m scripts.seed_test_users && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
