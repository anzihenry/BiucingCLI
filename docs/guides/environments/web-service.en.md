---
title: "Web Service Team Environment Standard"
status: current
owner: project-maintainers
updated: 2026-11-27
---

# Web Service Team Environment Standard

[中文](web-service.md) · Translation of the Chinese primary document.

> See [backend architecture](../../engineering/backend/architecture.en.md) for common architecture and Docker development/deployment targets. This document retains earlier environment details; the architecture governs conflicting targets, while actual support follows generated-project evidence.

## Goal

This document defines a standard development environment for a mid-sized Go web service team.

Scope:

- customer-facing HTTP API development with Go; internal service-to-service
  development belongs to the `microservice` template;
- local onboarding and daily development;
- dependency, runtime, and configuration consistency;
- test, build, containerization, and delivery automation.

This standard intentionally centers on the Go-native toolchain and uses a small repo-level command surface instead of a heavy framework layer.

## Design Principles

- Keep the build path Go-native: `go`, standard packages, and plain repo structure.
- Use one command entrypoint for onboarding and one for daily automation.
- Prefer the standard library first; add framework code only where it clearly improves developer speed.
- Pin the Go version in the repo.
- Separate local developer concerns from CI and deployment concerns.
- Keep environment configuration explicit and file-based by default.
- Start from a small starter, but leave a clear path to grow into a fuller team environment.

## Standard Stack

### Core Service Toolchain

- `Go`: language toolchain, module system, compiler, test runner, formatter.
- `Gin`: lightweight HTTP routing and middleware layer for service entrypoints.
- `net/http/httptest`: default HTTP-level testing surface.

### Environment and Tool Installation

- `Homebrew`: install workstation-level tools on macOS.
- Docker development images: pin project runtime and CLI versions.

### Dependencies

- `Go Modules`: canonical dependency management and version locking.
- `go.sum`: resolved dependency checksum lockfile that must be committed.

### Configuration

- YAML config files for checked-in local defaults.
- Environment variables for deployment-specific overrides when needed.

### Automation

- `Makefile`: stable command surface for developers and CI.
- `Docker`: reproducible local packaging and deployment parity.

Optional later:

- `golangci-lint`: aggregate lint runner.
- `air` or `reflex`: local hot-reload for service development.
- `buf`: only when the repo grows into protobuf-backed services.

## Tool Responsibilities

### Go Toolchain

Responsible for:

- module resolution;
- formatting, compilation, and test execution;
- native build and run workflows.

Not responsible for:

- environment bootstrapping across the whole workstation;
- container packaging policy;
- release orchestration beyond compiling binaries.

### Gin

Responsible for:

- HTTP routing;
- middleware composition;
- request and response handling at the transport layer.

Not responsible for:

- business logic ownership;
- repository or domain modeling conventions;
- configuration management.

### Go Modules

Responsible for:

- dependency declaration in `go.mod`;
- resolved checksum tracking in `go.sum`.

Rule:

- generated projects should be considered incomplete until `go.sum` exists and is committed.

### Homebrew

Responsible for:

- workstation tool installation from `Brewfile`.

Not responsible for:

- pinning per-project runtime versions.

### Host runtime managers

Not part of the supported workflow. Dockerfiles pin project tools inside development containers.

### Makefile

Responsible for:

- exposing the small, stable command set the team actually uses every day.

### Docker

Responsible for:

- building a runnable production-like image;
- verifying that the service can start from repo-managed configuration.

Everyday testing, building and running also execute inside the development container through Make/Compose.

## Standard Repository Layout

```text
.
├── cmd/
│   └── server/
│       └── main.go
├── internal/
│   ├── config/
│   ├── handler/
│   ├── model/
│   ├── repository/
│   ├── router/
│   └── service/
├── configs/
│   └── config.yaml
├── tests/
├── scripts/
│   ├── bootstrap
│   ├── doctor
│   └── ci/
├── Brewfile
├── Makefile
├── go.mod
├── go.sum
├── Dockerfile
└── README.md
```

## Directory Rules

### `cmd/`

Contains service entrypoints only.

Rule:

- keep application startup and dependency wiring here;
- do not let business logic accumulate in `cmd/`.

### `internal/`

Contains non-exported service code.

Use for:

- transport handlers;
- business logic services;
- repositories and data access adapters;
- response or domain models;
- router wiring;
- config parsing.

Rule:

- if code is specific to this service and should not be imported by other modules, it belongs under `internal/`.

### `configs/`

Contains checked-in local and development defaults.

Rule:

- keep one local default config file under version control;
- allow environment variables to override deploy-specific values when necessary.

### `tests/`

Contains HTTP-level and integration-style tests.

Rule:

- prefer fast request/response tests with `httptest` before adding heavier external-environment tests.

### `scripts/`

Contains bootstrap, environment checks, and CI wrappers.

Rule:

- scripts may call `go`, `docker`, and repo `make` targets;
- scripts should not duplicate stable logic already defined in `Makefile`.

## Source of Truth

The team should treat these files as the canonical sources of truth:

- `Brewfile`: workstation tools.
- `Dockerfile.dev`: pinned development runtime and CLI versions.
- `go.mod`: declared dependency graph.
- `go.sum`: resolved dependency lock state.
- `configs/*.yaml`: checked-in local defaults.
- `Makefile`: supported developer commands.
- `Dockerfile`: supported container packaging path.

The team should not treat personal shell setup, global Go installs, or ad hoc local scripts as source of truth.

## Required Root Files

### `Brewfile`

Optional host utilities such as the Docker CLI, `gh` and `jq`. A running Docker engine and Compose are required separately. Go and development CLIs are installed in the image.

### `Dockerfile.dev`

Pins Go and development CLIs in the development image. No host runtime configuration is shipped.

### `Makefile`

Should provide a stable interface such as:

- `make bootstrap`
- `make doctor`
- `make tidy`
- `make test`
- `make run`
- `make build`
- `make docker-build`

### `scripts/bootstrap`

Should:

- build the development image;
- initialize dependency/cache directories inside the development container.

### `scripts/doctor`

Should verify:

- Go is installed and matches the repo expectation;
- Docker is available when container workflows are required;
- `go.sum` exists;
- the service can load local config successfully.

## Standard Local Workflow

### First-Time Onboarding

Expected flow:

1. Install workstation tools from `Brewfile`.
2. Start the Docker engine and check Docker Compose availability.
3. Run `make bootstrap`.
4. Run `make test`.
5. Run `make run`.

### Daily Development

Expected flow:

1. Inside the development container, update dependencies intentionally with `go get` or direct module edits.
2. Regenerate `go.sum` through `go mod tidy`.
3. Run `make test`.
4. Run `make run` for local iteration.
5. Use `make docker-build` when validating packaging changes.

## Current `web-service` Template Assessment

The generated project now includes `cmd/server`, internal config, HTTP handlers,
services, repositories, response models, YAML defaults, `go.sum`, `Brewfile`,
bootstrap and doctor scripts, Docker development/runtime images,
and `make verify`. Authentication sessions use PostgreSQL and local login uses Dex;
no business user CRUD is generated.

The layout follows the [Go server module guidance](https://go.dev/doc/modules/layout):
commands live in `cmd` and implementation packages live in `internal`. Request
contexts reach the service and repository, following [Go's cancellation guidance](https://go.dev/doc/database/cancel-operations)
for future database or remote calls. YAML is a checked-in local default;
`CONFIG_FILE`, `SERVICE_NAME`, and `HTTP_PORT` let deployments select or override
their runtime configuration, consistent with [environment-based deployment config](https://12factor.net/config).

The repository's macOS platform suite tests a fresh generated project's Go code.
The web-service artifact workflow also builds the development image, runs
`make verify`, and builds the runtime image on Linux. A local Docker daemon is
still required to repeat that full workflow on a workstation.

## Recommendation

Keep the default starter small. Preserve the existing PostgreSQL, separate
migrations, readiness and OTel responsibilities; extend repositories for concrete
business requirements.


## Shared editor and CLI development container

The host needs Docker, Compose 2.24.4+, Git and Bash; Make is optional. No host Go
or mise is required. `make bootstrap` builds the image, initializes dedicated
home/cache volume ownership and downloads modules into mounted caches as the
named non-root `developer` user. Host test/build/verify commands exec into the
persistent app-dev container; the same commands inside it invoke Go directly.

VS Code Reopen in Container generates an ignored local Compose overlay using the
same project identity, UID/GID and ports as the CLI, prepares PostgreSQL, separate
migrations and Dex, and uses pinned gopls/Delve from the image. Optional Redis stays
independent. Closing the editor keeps the shared container running.

Run `make dev` to start Air, `make logs` for output and `make dev-stop` to stop
Air and its server. F5 stops Air before launching the API with Delve; alternatively
run `make debug` and use the container-only Attach configuration. Debug listens
only on container loopback, with no published debug port or extra privileges.
Stop debugging before restarting Air. Run database, migration, image and Compose
commands on the host.

Each project path has its own identity and named home/module/build/lint cache
volumes. Source is bind-mounted and never recursively chowned. Use consistent,
nonzero LOCAL_UID/LOCAL_GID and COMPOSE_PROJECT_NAME/HOST_PORT/IDP_PORT overrides
when launching the editor and CLI. After Dockerfile changes, bootstrap again and
reconnect the editor; down preserves data and caches.
