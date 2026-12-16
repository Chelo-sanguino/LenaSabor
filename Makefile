COMPOSE = docker compose -f infra/docker-compose.yml

.PHONY: up down logs build lint fmt test migrate seed

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f

build:
	$(COMPOSE) build

lint:
	$(COMPOSE) run --rm --no-deps backend ruff check app tests
	$(COMPOSE) run --rm --no-deps backend mypy app
	$(COMPOSE) run --rm --no-deps frontend npm run lint

fmt:
	$(COMPOSE) run --rm --no-deps backend ruff format app tests

test:
	$(COMPOSE) run --rm --no-deps backend pytest

migrate:
	$(COMPOSE) run --rm backend alembic upgrade head

seed:
	$(COMPOSE) run --rm backend python -m app.seed
