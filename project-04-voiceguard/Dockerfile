FROM python:3.12.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VOICEGUARD_ENV=docker \
    VOICEGUARD_DB_PATH=reports/voiceguard_audit.db

WORKDIR /app

COPY requirements.lock pyproject.toml ./
RUN pip install --no-cache-dir -r requirements.lock

COPY src ./src
COPY data ./data
COPY benchmarks ./benchmarks
COPY tests ./tests

RUN mkdir -p reports

CMD ["python", "-m", "src.main", "run"]
