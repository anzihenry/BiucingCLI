.DEFAULT_GOAL := help
APP_NAME={{PACKAGE_NAME}}
WORKTREE_ROOT ?=$(CURDIR)
WORKTREE_LABEL ?=$(shell basename "$(WORKTREE_ROOT)" | tr '[:upper:]' '[:lower:]' | tr -cs 'a-z0-9' '-' | sed 's/^-//; s/-$$//')
WORKTREE_ID ?=$(shell printf '%s' "$(WORKTREE_ROOT)" | shasum | cut -c1-8)
WORKTREE_SLUG ?=$(APP_NAME)-$(WORKTREE_ID)
COMPOSE_PROJECT_NAME ?=$(WORKTREE_SLUG)
IMAGE ?=$(WORKTREE_SLUG)
TAG ?=dev
IMAGE_REF := $(IMAGE):$(TAG)
COMPOSE ?=COMPOSE_PROJECT_NAME=$(COMPOSE_PROJECT_NAME) docker compose
DOCKER ?=docker
BUILDER_IMAGE ?=node:24.19.0-bookworm-slim
RUNTIME_IMAGE ?=node:24.19.0-bookworm-slim
DEV_BASE_IMAGE ?=node:24.19.0-bookworm
DEV_COMPOSE_FILE ?=compose.dev.yaml
DEV_SERVICE ?=frontend-dev
DEV_DOCKERFILE ?=Dockerfile.dev
DEV_PORT ?=5173
DEV_HOST_PORT ?=$(DEV_PORT)
HOST_PORT ?=8080
CONTAINER_PORT ?=3000
RUNTIME_CONTAINER ?=$(WORKTREE_SLUG)-production-smoke
PNPM_HOME ?=/home/node/.local/share/pnpm
PNPM_STORE_DIR ?=/pnpm-store
export COMPOSE_PROJECT_NAME
export DEV_HOST_PORT
export DEV_PORT
export HOST_PORT
export CONTAINER_PORT
export PNPM_HOME
export PNPM_STORE_DIR
export DEV_BASE_IMAGE

DEV_UID ?=$(shell id -u)
DEV_GID ?=$(shell id -g)
export DEV_UID DEV_GID
export DEV_DOCKERFILE
ifneq ($(origin SSR_PRIVATE_TOKEN),undefined)
export SSR_PRIVATE_TOKEN
endif
DEV_RUN = $(COMPOSE) -f $(DEV_COMPOSE_FILE) exec -T $(if $(filter undefined,$(origin SSR_PRIVATE_TOKEN)),,--env SSR_PRIVATE_TOKEN) $(DEV_SERVICE)
ifeq ($(BIUCING_DEV_CONTAINER),1)
DEV_RUN =
endif

.PHONY: dev-up devcontainer-config
# A running editor container must not be recreated by ordinary Make commands.
dev-up:
ifneq ($(BIUCING_DEV_CONTAINER),1)
	@if ! $(COMPOSE) -f $(DEV_COMPOSE_FILE) ps --status running --services | grep -qx '$(DEV_SERVICE)'; then $(COMPOSE) -f $(DEV_COMPOSE_FILE) up -d $(DEV_SERVICE); fi
endif

devcontainer-config:
	./scripts/devcontainer-init "$(COMPOSE_PROJECT_NAME)" "$(DEV_UID)" "$(DEV_GID)" "$(DEV_HOST_PORT)" "$(DEV_PORT)" "$(DEV_DOCKERFILE)" "$(DEV_BASE_IMAGE)"

install lockfile-update dev-shell lint typecheck test build preview browser-install browser-smoke format format-check: dev-up

.PHONY: worktree-info worktree-doctor worktree-compose-config clean-worktree bootstrap bootstrap-full install lockfile-update doctor dev dev-shell lint typecheck test verify build preview browser-install browser-smoke browser-smoke-production format format-check docker-build docker-run clean help

worktree-info:
	@printf '%s\n' "Worktree root: $(WORKTREE_ROOT)"
	@printf '%s\n' "Worktree label: $(WORKTREE_LABEL)"
	@printf '%s\n' "Worktree ID: $(WORKTREE_ID)"
	@printf '%s\n' "Worktree slug: $(WORKTREE_SLUG)"
	@printf '%s\n' "Compose project: $(COMPOSE_PROJECT_NAME)"
	@printf '%s\n' "Dev URL: http://127.0.0.1:$(DEV_HOST_PORT)"
	@printf '%s\n' "Runtime URL: http://127.0.0.1:$(HOST_PORT)"
	@printf '%s\n' "Production smoke container: $(RUNTIME_CONTAINER)"
	@printf '%s\n' "Image ref: $(IMAGE_REF)"
	@printf '%s\n' "Builder image: $(BUILDER_IMAGE)"
	@printf '%s\n' "Runtime base image: $(RUNTIME_IMAGE)"
	@printf '%s\n' "Development base image: $(DEV_BASE_IMAGE)"
	@printf '%s\n' "Compose file: $(DEV_COMPOSE_FILE)"
	@printf '%s\n' "pnpm home: $(PNPM_HOME)"
	@printf '%s\n' "pnpm store (container): $(PNPM_STORE_DIR)" "Cache volume: $(COMPOSE_PROJECT_NAME)_frontend-pnpm-store"

worktree-doctor:
	@$(MAKE) --no-print-directory worktree-info
	@if [ "$(DEV_HOST_PORT)" = "5173" ]; then printf '%s\n' "Warning: DEV_HOST_PORT uses the default 5173; override it when another worktree is running."; fi
	@if [ "$(HOST_PORT)" = "8080" ]; then printf '%s\n' "Warning: HOST_PORT uses the default 8080; override it when another runtime container is running."; fi
	@if ! command -v lsof >/dev/null 2>&1; then printf '%s\n' "Port occupancy checks skipped: lsof is not available."; else \
		if lsof -nP -iTCP:$(DEV_HOST_PORT) -sTCP:LISTEN >/dev/null 2>&1; then printf '%s\n%s\n' "Warning: DEV_HOST_PORT $(DEV_HOST_PORT) is already in use." "Suggested override: DEV_HOST_PORT=$$(( $(DEV_HOST_PORT) + 10000 )) make dev"; fi; \
		if lsof -nP -iTCP:$(HOST_PORT) -sTCP:LISTEN >/dev/null 2>&1; then printf '%s\n%s\n' "Warning: HOST_PORT $(HOST_PORT) is already in use." "Suggested override: HOST_PORT=$$(( $(HOST_PORT) + 10000 )) make docker-run"; fi; \
	fi
	@printf '%s\n' "Compose config check: make worktree-compose-config"

worktree-compose-config:
	@if ! command -v docker >/dev/null 2>&1; then printf '%s\n' "Docker is not available; cannot render Compose config."; exit 1; fi
	$(COMPOSE) -f $(DEV_COMPOSE_FILE) config

clean-worktree:
	$(COMPOSE) -f $(DEV_COMPOSE_FILE) down --remove-orphans --volumes
	@$(DOCKER) rm -f "$(RUNTIME_CONTAINER)" >/dev/null 2>&1 || true

bootstrap: doctor
ifneq ($(BIUCING_DEV_CONTAINER),1)
	$(COMPOSE) -f $(DEV_COMPOSE_FILE) build $(DEV_SERVICE) frontend-init
	$(COMPOSE) -f $(DEV_COMPOSE_FILE) up -d $(DEV_SERVICE)
endif
	$(DEV_RUN) pnpm install --frozen-lockfile

bootstrap-full:
	$(MAKE) bootstrap DEV_DOCKERFILE=Dockerfile.dev.full

doctor:
	./scripts/doctor

install:
	$(DEV_RUN) pnpm install --frozen-lockfile

lockfile-update:
	$(DEV_RUN) pnpm install --no-frozen-lockfile

dev: install
	$(DEV_RUN) pnpm dev --host 0.0.0.0 --port $(DEV_PORT) --strictPort

dev-shell:
ifeq ($(BIUCING_DEV_CONTAINER),1)
	bash
else
	$(COMPOSE) -f $(DEV_COMPOSE_FILE) exec $(DEV_SERVICE) bash
endif

lint:
	$(DEV_RUN) pnpm lint

typecheck:
	$(DEV_RUN) pnpm typecheck

test:
	$(DEV_RUN) pnpm test

verify: doctor format-check lint typecheck test build

build:
	$(DEV_RUN) pnpm build

preview:
	$(DEV_RUN) pnpm preview --host 0.0.0.0 --port $(DEV_PORT)

browser-install:
	$(DEV_RUN) bash -lc "pnpm install --frozen-lockfile && pnpm browser:install"

browser-smoke:
	$(DEV_RUN) pnpm browser:smoke

browser-smoke-production: docker-build browser-install
	DOCKER="$(DOCKER)" IMAGE_REF="$(IMAGE_REF)" HOST_PORT="$(HOST_PORT)" CONTAINER_PORT="$(CONTAINER_PORT)" RUNTIME_CONTAINER="$(RUNTIME_CONTAINER)" DEV_COMPOSE_FILE="$(DEV_COMPOSE_FILE)" DEV_SERVICE="$(DEV_SERVICE)" DEV_DOCKERFILE="$(DEV_DOCKERFILE)" COMPOSE_PROJECT_NAME="$(COMPOSE_PROJECT_NAME)" ./scripts/browser-smoke-production

format:
	$(DEV_RUN) pnpm format

format-check:
	$(DEV_RUN) pnpm format:check

docker-build:
	$(DOCKER) build --build-arg BUILDER_IMAGE=$(BUILDER_IMAGE) --build-arg RUNTIME_IMAGE=$(RUNTIME_IMAGE) -t $(IMAGE_REF) .

docker-run:
	$(DOCKER) run --rm --env PORT=$(CONTAINER_PORT) --env SSR_PRIVATE_TOKEN -p $(HOST_PORT):$(CONTAINER_PORT) $(IMAGE_REF)

clean:
	$(COMPOSE) -f $(DEV_COMPOSE_FILE) down --remove-orphans
	@$(DOCKER) rm -f "$(RUNTIME_CONTAINER)" >/dev/null 2>&1 || true

help:
	@printf '%s\n' "Common commands:" "  make bootstrap  Prepare project dependencies and tooling" "  make doctor     Check the local environment" "  make lint       Run static checks" "  make test       Run automated tests" "  make verify     Run the template quality gate" "  make build      Build the project" "  make clean      Remove generated build state" "  make help       Show this command contract"
