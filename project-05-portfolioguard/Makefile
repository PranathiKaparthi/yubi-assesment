PYTHON := python

.PHONY: help setup run test benchmark stress dashboard lint typecheck docker-build docker-run

help:
	@echo "Targets: setup, run, test, benchmark, stress, dashboard, lint, typecheck, docker-build, docker-run"

setup:
	uv venv --python 3.12 .venv
	uv pip install -r requirements.lock

run:
	$(PYTHON) -m src.main run

test:
	$(PYTHON) -m coverage run --source=src -m pytest --junitxml=reports/test_results.xml
	$(PYTHON) -m coverage json -o reports/coverage.json
	$(PYTHON) -m coverage report

benchmark:
	$(PYTHON) -m benchmarks.performance

stress:
	$(PYTHON) -m benchmarks.stress_test

dashboard:
	$(PYTHON) -m streamlit run src/dashboard/app.py

lint:
	$(PYTHON) -m ruff check src tests benchmarks data

typecheck:
	$(PYTHON) -m mypy src

docker-build:
	docker build -t portfolioguard-ai:latest .

docker-run:
	docker run --rm portfolioguard-ai:latest
