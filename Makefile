.PHONY: help dev up down install test lint fmt eval gate clean

help:
	@echo "make install  - install backend + frontend deps"
	@echo "make up       - start postgres + backend in docker"
	@echo "make down     - stop docker services"
	@echo "make dev      - run backend locally (uvicorn --reload)"
	@echo "make test     - run pytest"
	@echo "make lint     - ruff + mypy"
	@echo "make fmt      - ruff format + fix"
	@echo "make eval     - run full evaluation harness"
	@echo "make gate     - run CI gate (lint + test + eval regression)"

install:
	cd backend && uv sync --all-groups

up:
	docker compose -f infrastructure/docker-compose.yml up -d

down:
	docker compose -f infrastructure/docker-compose.yml down

dev:
	cd backend && uvicorn app.main:app --reload --port 8000

test:
	cd backend && pytest -q

lint:
	cd backend && ruff check . && mypy app

fmt:
	cd backend && ruff format . && ruff check --fix .

eval:
	cd backend && python -m app.eval.runner

gate: lint test eval
	@echo "Phase gate passed."

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
