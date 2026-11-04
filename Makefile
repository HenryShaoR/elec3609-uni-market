include .env
export

.PHONY: all dev prod lint test test-backend coverage clean reset

COMPOSE         := docker compose
BACKEND_FILES   := $(shell find backend -type f ! -path '*/__pycache__/*' ! -path '*/.venv/*')
FRONTEND_FILES  := $(shell find frontend/src frontend/public frontend/index.html frontend/package.json -type f 2>/dev/null)

# Installs/Builds
.backend-built: $(BACKEND_FILES) backend/Dockerfile
	$(COMPOSE) --profile dev build backend
	touch $@

.frontend-built: $(FRONTEND_FILES) frontend/Dockerfile
	$(COMPOSE) --profile dev build frontend
	touch $@

build-frontend:
	npm --prefix ./frontend run build

# Development
dev: .backend-built
	stripe listen --all-snapshot --forward-to localhost:$(FRONTEND_PORT)/api/payments/webhook/ &
	$(COMPOSE) --profile dev up --build --remove-orphans

# Production
prod: .backend-built
	$(COMPOSE) --profile prod up --build --remove-orphans -d
	@echo "Docker compose done"

# Linting and Tests
fix-lint:
	npm --prefix ./frontend run lint -- --fix

lint: .frontend-built
	$(COMPOSE) --profile dev run --rm --no-deps frontend \
		npm run lint

test-backend: .backend-built
	$(COMPOSE) --profile dev run --rm -e DB_HOST=db \
		-e DB_USER=$${DB_ROOT_USER:-root} \
		-e DB_PASSWORD=$${DB_ROOT_PASSWORD:-abcd1234_root} \
		backend \
		python manage.py test --noinput

coverage: .backend-built
	$(COMPOSE) --profile dev run --rm -e DB_HOST=db \
		-e DB_USER=$${DB_ROOT_USER:-root} \
		-e DB_PASSWORD=$${DB_ROOT_PASSWORD:-abcd1234_root} \
		backend \
		sh -c "coverage run --rcfile=.coveragerc manage.py test --noinput && coverage report --rcfile=.coveragerc && coverage html --rcfile=.coveragerc"

test: lint test-backend

# Cleanup
clean:
	rm -f .backend-built .frontend-built
	rm -rf backend/.coverage backend/htmlcov
	$(COMPOSE) --profile dev --profile prod down --remove-orphans

reset:
	rm -f .backend-built .frontend-built
	rm -rf backend/.coverage backend/htmlcov
	$(COMPOSE) --profile dev --profile prod down --volumes --remove-orphans
