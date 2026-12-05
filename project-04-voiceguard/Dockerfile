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

RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/reports \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import importlib; importlib.import_module('src.main')" || exit 1

CMD ["python", "-m", "src.main", "run"]
