COMPOSE ?= docker compose
WAIT_TIMEOUT ?= 240
PROD_ENV ?= .env.production
PROD_PROJECT ?=
DEV := $(COMPOSE) --env-file .env -f docker-compose.yml
PROD := $(COMPOSE) $(if $(PROD_PROJECT),--project-name "$(PROD_PROJECT)") --env-file "$(PROD_ENV)" -f compose.production.yml

.DEFAULT_GOAL := dev
.NOTPARALLEL:
.PHONY: up dev prod prod-local prod-config down prod-down prod-local-down migrate seed test test-backend test-frontend logs prod-logs ps prod-ps prod-reload-tls

.env:
	cp .env.example .env

.env.application .env.application.production:
	cp .env.application.example $@

.env.production:
	cp .env.production.example .env.production
	@echo Fill in .env.production and install the TLS certificate. See docs/production.md.

up: dev

dev: .env .env.application
	$(DEV) config --quiet
	$(DEV) build backend test frontend frontend-test
	$(DEV) stop frontend backend
	$(DEV) rm -f test frontend-test migrate seed keycloak-theme
	$(DEV) up -d --wait --wait-timeout $(WAIT_TIMEOUT) frontend
	@echo Frontend: http://localhost:5173
	@echo API: http://localhost:8000/docs
	@echo Keycloak: http://localhost:8180

prod-config: $(PROD_ENV)
	$(PROD) config --quiet

prod: .env.application.production prod-config
	$(PROD) build backend keycloak nginx
	$(PROD) run --rm --no-deps -T nginx-check
	$(PROD) stop nginx backend
	$(PROD) rm -f db-bootstrap migrate db-grants seed identity-config
	$(PROD) up -d --wait --wait-timeout $(WAIT_TIMEOUT) nginx
	@echo Open PUBLIC_ORIGIN from the production env file.

prod-local:
	$(MAKE) prod PROD_ENV=.env.production.local PROD_PROJECT=vibedebate-production-local

down: .env
	$(DEV) down

prod-down: $(PROD_ENV)
	$(PROD) down

prod-local-down:
	$(MAKE) prod-down PROD_ENV=.env.production.local PROD_PROJECT=vibedebate-production-local

migrate: .env
	$(DEV) stop frontend backend
	$(DEV) run --rm --build migrate

seed: .env
	$(DEV) stop frontend backend
	$(DEV) run --rm --build seed

test: test-backend test-frontend

test-backend: .env
	$(DEV) build test
	$(DEV) run --rm test pytest $(TEST_ARGS)

test-frontend: .env
	$(DEV) build frontend-test
	$(DEV) run --rm --no-deps frontend-test

logs: .env
	$(DEV) logs -f backend frontend

prod-logs: $(PROD_ENV)
	$(PROD) logs -f nginx backend keycloak

ps: .env
	$(DEV) ps -a

prod-ps: $(PROD_ENV)
	$(PROD) ps -a

prod-reload-tls: prod-config
	$(PROD) exec -T nginx sh -c 'nginx -t -c /tmp/nginx.conf && nginx -s reload -c /tmp/nginx.conf'
