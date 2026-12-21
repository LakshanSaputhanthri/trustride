# TrustRide — common tasks. Run `make` to list them.
#
# Two ways to run:
#   Docker (everything in containers):  make up
#   Local  (fast reload, Postgres in Docker or installed): make setup  then  make dev
# Both create the platform admin for /super/: superadmin / userpassword (DEBUG only).

.DEFAULT_GOAL := help
SHELL := /bin/bash

COMPOSE := docker compose
BACKEND := backend
FRONTEND := frontend
UV := cd $(BACKEND) && uv run

.PHONY: help env setup db-check dev dev-api dev-web worker services services-down \
        migrate makemigrations superuser shell messages test lint check \
        up up-d down logs ps build restart superuser-docker shell-docker migrate-docker \
        reset-db clean

help: ## Show this list
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | \
	  awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

# ---------------------------------------------------------------- setup

env: ## Create backend/.env and frontend/.env.local from the examples (keeps existing ones)
	@test -f $(BACKEND)/.env || { cp $(BACKEND)/.env.example $(BACKEND)/.env && echo "created backend/.env"; }
	@test -f $(FRONTEND)/.env.local || { cp $(FRONTEND)/.env.example $(FRONTEND)/.env.local && echo "created frontend/.env.local"; }

setup: env ## Local setup: install backend + frontend dependencies and migrate
	cd $(BACKEND) && uv sync
	-corepack enable >/dev/null 2>&1
	cd $(FRONTEND) && pnpm install
	$(UV) python manage.py compilemessages --ignore=.venv
	$(MAKE) migrate
	$(UV) python manage.py create_dev_superadmin
	@echo
	@echo "Done. Next: 'make dev', then log into http://localhost:8000/super/ as superadmin / userpassword."

# ---------------------------------------------------------------- local run

dev: ## Run Django (:8000) and Next.js (:3000) together; Ctrl+C stops both
	@echo "Platform admin: http://localhost:8000/super/  (superadmin / userpassword)"
	@echo "Company admin:  http://admin.localhost:3000   Company site: http://<slug>.localhost:3000"
	@$(MAKE) -j2 --no-print-directory dev-api dev-web

dev-api: ## Run only Django on :8000
	$(UV) python manage.py runserver localhost:8000

dev-web: ## Run only Next.js on :3000
	cd $(FRONTEND) && pnpm dev

worker: ## Run a Celery worker + beat (only needed when CELERY_TASK_ALWAYS_EAGER=false)
	$(UV) celery -A config worker -B -l info

services: ## Start only Postgres + Redis in Docker (for local dev)
	$(COMPOSE) up -d db redis

services-down: ## Stop Postgres + Redis
	$(COMPOSE) stop db redis

migrate: db-check ## Apply database migrations
	$(UV) python manage.py migrate

db-check: ## Check that Django can reach the database in backend/.env
	@$(UV) python manage.py shell -c "from django.db import connection; connection.ensure_connection()" >/dev/null 2>&1 || { \
	  echo "Cannot connect to the database set in backend/.env (DATABASE_URL)."; \
	  echo "Start one with 'make services' (Docker), or create the user and database in your own Postgres:"; \
	  echo "  CREATE ROLE trustride LOGIN PASSWORD 'trustride' CREATEDB;"; \
	  echo "  CREATE DATABASE trustride OWNER trustride;"; \
	  echo "and make sure the port in DATABASE_URL is the one that server listens on."; \
	  exit 1; }

makemigrations: ## Create new migrations from model changes
	$(UV) python manage.py makemigrations

superuser: ## Create another platform admin for /super/ (local)
	$(UV) python manage.py createsuperuser

seed: ## Add sample data (make seed c=j-k for an existing company; add reset=1 to replace it)
	cd backend && uv run python manage.py seed_demo $(if $(c),--company $(c)) $(if $(reset),--reset)

shell: ## Django shell (local)
	$(UV) python manage.py shell

messages: ## Compile Sinhala translations
	$(UV) python manage.py compilemessages -l si --ignore=.venv

# ---------------------------------------------------------------- checks

test: ## Run backend tests
	$(UV) pytest

lint: ## Lint the frontend
	cd $(FRONTEND) && pnpm lint

check: test lint ## Tests + lint + frontend build
	cd $(FRONTEND) && pnpm build

# ---------------------------------------------------------------- docker

up: env ## Build and run the whole stack in Docker (foreground)
	$(COMPOSE) up --build

up-d: env ## Same, in the background
	$(COMPOSE) up --build -d

down: ## Stop the Docker stack
	$(COMPOSE) down

build: env ## Rebuild the Docker images
	$(COMPOSE) build

restart: ## Restart the Docker stack
	$(COMPOSE) restart

logs: ## Follow Docker logs (make logs s=worker for one service)
	$(COMPOSE) logs -f $(s)

ps: ## Show Docker services
	$(COMPOSE) ps

migrate-docker: ## Apply migrations in the api container
	$(COMPOSE) exec api python manage.py migrate

superuser-docker: ## Create another platform admin in the api container
	$(COMPOSE) exec api python manage.py createsuperuser

unseed: ## Remove the sample data again (make unseed c=j-k)
	cd backend && uv run python manage.py seed_demo --remove $(if $(c),--company $(c))

seed-docker: ## Add sample data in the api container (c=<slug>, reset=1 as for seed)
	docker compose exec api python manage.py seed_demo $(if $(c),--company $(c)) $(if $(reset),--reset)

shell-docker: ## Django shell in the api container
	$(COMPOSE) exec api python manage.py shell

# ---------------------------------------------------------------- cleanup

reset-db: ## DELETE the Docker database volume and start fresh
	@read -p "This deletes all data in the Docker database. Type 'yes': " ans && [ "$$ans" = yes ]
	$(COMPOSE) down -v

clean: ## Remove local build output (.next, __pycache__)
	rm -rf $(FRONTEND)/.next
	find $(BACKEND) -name __pycache__ -type d -prune -exec rm -rf {} +
