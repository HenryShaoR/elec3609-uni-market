.PHONY: all frontend backend services test test-backend lint build clean reset

BACKEND_FILES := $(shell find backend -type f ! -path '*/__pycache__/*')

all: backend frontend

frontend: .npm-installed
	npm --prefix ./frontend run dev

.npm-installed: frontend/package.json frontend/package-lock.json
	npm --prefix ./frontend install
	touch $@

backend: .backend-built | services
	docker compose -f backend/docker-compose.yml up --no-deps backend

# Postgres and the Mailpit inbox. Detached, and left alone if already running.
services:
	docker compose -f backend/docker-compose.yml up -d --no-recreate db mail

.backend-built: $(BACKEND_FILES) backend/docker-compose.yml | services
	docker compose -f backend/docker-compose.yml up --build --no-deps -d backend
	touch $@

lint: .npm-installed
	npm --prefix ./frontend run lint

build: .npm-installed
	npm --prefix ./frontend run build

test-backend: | services
	@if [ -f "./backend/venv/bin/python" ]; then \
		./backend/venv/bin/python backend/manage.py test; \
	else \
		docker compose -f backend/docker-compose.yml run --rm --no-deps backend \
			python manage.py test; \
	fi

test: lint build test-backend

clean:
	rm -f .npm-installed .backend-built
	docker compose -f backend/docker-compose.yml down --remove-orphans

# Same as clean, but also drops the database volume.
reset:
	rm -f .npm-installed .backend-built
	docker compose -f backend/docker-compose.yml down --volumes --remove-orphans
