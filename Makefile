.PHONY: all frontend backend test test-backend lint build clean #redis

BACKEND_FILES := $(shell find backend -type f ! -path '*/__pycache__/*')

all: backend frontend

frontend: .npm-installed
	npm --prefix ./frontend run dev

.npm-installed: frontend/package.json frontend/package-lock.json
	npm --prefix ./frontend install
	touch $@

backend: .backend-built
	docker compose -f backend/docker-compose.yml up --no-deps backend

#redis:
#	docker compose -f backend/docker-compose.yml up -d --no-recreate redis

.backend-built: $(BACKEND_FILES) backend/docker-compose.yml #| redis
	docker compose -f backend/docker-compose.yml up --build --no-deps -d backend
	touch $@

lint: .npm-installed
	npm --prefix ./frontend run lint

build: .npm-installed
	npm --prefix ./frontend run build

test-backend:
	@if [ -f "./backend/venv/bin/python" ]; then \
		./backend/venv/bin/python backend/manage.py test; \
	else \
		python3 backend/manage.py test; \
	fi

test: lint build test-backend

clean:
	rm -f .npm-installed .backend-built
	docker compose -f backend/docker-compose.yml down --volumes --remove-orphans
