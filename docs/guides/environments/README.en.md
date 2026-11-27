---
title: "Team environment guides"
status: current
owner: project-maintainers
updated: 2026-11-27
---

# Team environment guides

[中文](README.md) · Translation of the Chinese primary document.

Repeatable environment configuration and tool responsibilities. Engineering documents own architecture rules. Existing detailed documents retain their original language.

| Document | Status |
| --- | --- |
| [Android Team Environment Standard](android.en.md) | current |
| [Apple Team Environment Standard](apple.en.md) | current |
| [HarmonyOS Team Environment Standard](harmonyos.en.md) | current |
| [Microservice Team Environment Standard](micro-service.en.md) | current |
| [Web Service Team Environment Standard](web-service.en.md) | current |

[Documentation map](../../README.en.md).

## Development environment responsibilities

Frontend (CSR/SSG/SSR), web-service, micro-service and worker use Docker + Make:
`make bootstrap` prepares the development container and `make verify` runs its
checks. Dockerfiles own runtime and CLI versions; Make/Compose defaults must match.
These templates do not ship mise configuration, tool scripts or host task aliases.
Custom host development is outside the supported template contract. A running
Docker engine and Docker Compose are required; bundled Brewfiles only describe
optional host utilities, not project runtimes.

Apple, Android and HarmonyOS retain `.mise.toml` and `scripts/tools`. Install mise,
review the configuration, then use:

```sh
make tools-install
make tools-doctor
mise run bootstrap
mise run verify
```

Native tasks activate tools and delegate to existing Makefiles and platform
toolchains. Native bootstrap also activates mise when invoked directly.
`./scripts/tools exec COMMAND` supports non-interactive execution. Xcode, SDKs,
simulators and OS dependencies retain their own setup and doctor checks. Apple
installs tools with the real user home; Tuist commands keep their isolated home.
Java's major version is a compatibility constraint; use `mise lock` to pin the
resolved version. Container images do not install mise.

Frontend CSR/SSG/SSR also ship Dev Container configuration. The editor and host Make
commands use the same persistent non-root development service and dependency
volumes. Bootstrap installs dependencies; Make commands inside the container run
pnpm directly. See the generated README for UID/GID, ports and lifecycle details.
