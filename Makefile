.DEFAULT_GOAL := help
SHELL := /usr/bin/env bash

COMPOSE ?= $(shell docker compose version >/dev/null 2>&1 && echo "docker compose" || echo "docker-compose")

.PHONY: help start down build logs status test clean deploy-cloudrun

help: ## Show available ReviewX AI Make targets
	@printf "\n\033[1mReviewX AI — Developer & Deployment Commands\033[0m\n\n"
	@awk 'BEGIN {FS = ":.*##"} /^[a-zA-Z0-9_-]+:.*##/ {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@printf "\n"

start: ## Build (if needed) and start the full-stack Docker Compose environment
	@echo "Starting ReviewX AI stack..."
	$(COMPOSE) up -d --build
	@echo "Waiting for backend healthcheck (http://localhost:8000/api/health)..."
	@for i in $$(seq 1 30); do \
		if curl -sf http://localhost:8000/api/health >/dev/null 2>&1; then \
			break; \
		fi; \
		sleep 1; \
	done
	@printf "\n\033[32mReviewX AI is running!\033[0m\n"
	@echo "  Frontend:    http://localhost:3000"
	@echo "  Backend API: http://localhost:8000/api/health"
	@echo "  Logs:        make logs"
	@echo "  Stop:        make down"

down: ## Stop and remove containers and networks cleanly
	$(COMPOSE) down --remove-orphans

build: ## Build Docker images for backend and frontend
	$(COMPOSE) build

logs: ## Follow container logs across all services
	$(COMPOSE) logs -f

status: ## Show running container status
	$(COMPOSE) ps

test: ## Run backend pytest suite and frontend TypeScript + Vite build check
	@echo "==> Running backend pytest suite..."
	@if $(COMPOSE) ps --status running --services 2>/dev/null | grep -qx "backend"; then \
		$(COMPOSE) exec -T backend env REVIEWX_SIM_DELAY_MS=0 pytest -v; \
	elif [ -x backend/.venv/bin/pytest ]; then \
		cd backend && REVIEWX_SIM_DELAY_MS=0 .venv/bin/pytest -v; \
	else \
		cd backend && REVIEWX_SIM_DELAY_MS=0 python3 -m pytest -v; \
	fi
	@echo "==> Running frontend type-check and production build..."
	@cd frontend && npx tsc --noEmit && npm run build

clean: ## Stop containers and remove volumes, networks, and orphans
	$(COMPOSE) down -v --remove-orphans

deploy-cloudrun: ## Build and deploy unified container to Google Cloud Run
	./deploy/deploy-cloudrun.sh
