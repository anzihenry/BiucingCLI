# Bootstrap/help/cleanup do not require an activated shell.
.DEFAULT_GOAL := help
HARMONY_SETUP_GOALS := bootstrap tools-install tools-doctor help clean-worktree worktree-info worktree-doctor worktree-debug-identity
HARMONY_GOALS := $(if $(MAKECMDGOALS),$(MAKECMDGOALS),help)
HARMONY_WRAP := $(if $(filter-out $(HARMONY_SETUP_GOALS),$(HARMONY_GOALS)),$(if $(filter 1,$(HARMONY_TOOLS_READY)),,1))
ifeq ($(HARMONY_WRAP),1)
ifneq ($(filter bootstrap tools-install,$(HARMONY_GOALS)),)
$(error Run bootstrap/tools-install separately before development targets)
endif
.PHONY: $(HARMONY_GOALS)
$(firstword $(HARMONY_GOALS)):
	@./scripts/tools exec ./scripts/harmony-env exec $(MAKE) HARMONY_TOOLS_READY=1 $(HARMONY_GOALS)
$(filter-out $(firstword $(HARMONY_GOALS)),$(HARMONY_GOALS)): $(firstword $(HARMONY_GOALS))
	@:
else
SHELL := /bin/sh
.NOTPARALLEL:
HVIGOR ?= hvigorw

APP_NAME={{PROJECT_NAME}}
WORKTREE_ROOT := $(shell pwd -P)
WORKTREE_LABEL ?= $(shell basename "$(WORKTREE_ROOT)" | tr '[:upper:]' '[:lower:]' | tr -cs 'a-z0-9' '-' | sed 's/^-//; s/-$$//')
WORKTREE_ID ?= $(shell printf '%s' "$(WORKTREE_ROOT)" | shasum | cut -c1-8)
WORKTREE_SLUG ?= $(APP_NAME)-$(WORKTREE_ID)
HVIGOR_USER_HOME ?= $(WORKTREE_ROOT)/.hvigor/user-home
OHPM_CACHE ?= $(WORKTREE_ROOT)/.ohpm/cache
OH_MODULES_DIR ?= $(WORKTREE_ROOT)/oh_modules
MODULE_BUILD_DIR ?= $(WORKTREE_ROOT)/{{HARMONY_MODULE_NAME}}/build
LOCAL_PROPERTIES ?= $(WORKTREE_ROOT)/local.properties
HVIGOR_PROPS := -p module={{HARMONY_MODULE_NAME}}

export HVIGOR_USER_HOME
export OHPM_CACHE


.PHONY: bootstrap doctor verify-supply-chain lint test build package artifact-info verify verify-release-artifact release-preflight release signing-info clean open worktree-info worktree-doctor worktree-debug-identity clean-worktree help

bootstrap:
	./scripts/bootstrap

doctor:
	./scripts/doctor

verify-supply-chain:
	./scripts/verify-supply-chain

lint test build release-preflight release: verify-supply-chain

lint:
	./scripts/lint

test: core-test test-native verify-di


build: doctor components-restore di-shell
	"$(HVIGOR)" assembleHap --mode module $(HVIGOR_PROPS)

package: build

artifact-info:
	./scripts/artifact-info

verify-release-artifact:
	./scripts/verify-release-artifact

verify: verify-supply-chain doctor lint test build artifact-info

release-preflight:
	./scripts/release-preflight

release:
	./scripts/release-build

signing-info:
	@printf '%s\n' "Configure signing in DevEco Studio or copy docs/release-signing.local.properties.example to local.properties, then run make release-preflight and make release."

clean:
	"$(HVIGOR)" clean

open: ide-setup
	"$(DEVECO_HOME)/Contents/MacOS/devecostudio" "$(CURDIR)"

worktree-info:
	@printf '%s\n' "Project: {{PROJECT_NAME}}"
	@printf '%s\n' "Worktree root: $(WORKTREE_ROOT)"
	@printf '%s\n' "WORKTREE_LABEL: $(WORKTREE_LABEL)"
	@printf '%s\n' "WORKTREE_ID: $(WORKTREE_ID)"
	@printf '%s\n' "WORKTREE_SLUG: $(WORKTREE_SLUG)"
	@printf '%s\n' "HVIGOR_USER_HOME: $(HVIGOR_USER_HOME)"
	@printf '%s\n' "OHPM_CACHE: $(OHPM_CACHE)"
	@printf '%s\n' "oh_modules: $(OH_MODULES_DIR)"
	@printf '%s\n' "Module build dir: $(MODULE_BUILD_DIR)"
	@printf '%s\n' "local.properties: $(LOCAL_PROPERTIES)"
	@printf '%s\n' "Actual bundle name: {{BUNDLE_NAME}} (shared across worktrees)."

worktree-doctor:
	@printf '%s\n' "Checking HarmonyOS worktree isolation..."
	@test -n "$(WORKTREE_ID)" || (printf '%s\n' "WORKTREE_ID is empty" && exit 1)
	@case "$(HVIGOR_USER_HOME)" in "$(WORKTREE_ROOT)"/*) ;; *) printf '%s\n' "HVIGOR_USER_HOME should stay inside this worktree: $(HVIGOR_USER_HOME)"; exit 1;; esac
	@case "$(OHPM_CACHE)" in "$(WORKTREE_ROOT)"/*) ;; *) printf '%s\n' "OHPM_CACHE should stay inside this worktree: $(OHPM_CACHE)"; exit 1;; esac
	@if [ -f "$(LOCAL_PROPERTIES)" ]; then printf '%s\n' "local.properties is local to this worktree and must remain untracked."; else printf '%s\n' "local.properties is absent; make release requires local signing material."; fi
	@printf '%s\n' "Debug identity check: make worktree-debug-identity"
	@printf '%s\n' "HarmonyOS worktree isolation looks ready."

worktree-debug-identity:
	@printf '%s\n' "HarmonyOS debug identity status"
	@printf '%s\n' "Base bundle name: {{BUNDLE_NAME}}"
	@printf '%s\n' "Status: all worktrees install the same bundle; parallel installation is not isolated."
	@printf '%s\n' "AppScope/app.json5 remains the source of truth for bundleName."

clean-worktree:
	./scripts/harmony-env clean

help:
	@printf '%s\n' "Common commands:" "  make bootstrap  Prepare project dependencies and tooling" "  make doctor     Check the local environment" "  make lint       Run static checks" "  make test       Run automated tests" "  make verify     Run the template quality gate" "  make build      Build the project" "  make clean      Remove generated build state" "  make help       Show this command contract"

.PHONY: components-bootstrap components-verify components-info di-shell verify-di core-test test-native
components-bootstrap: doctor ide-setup
	./scripts/components bootstrap
components-verify:
	./scripts/components verify
components-info:
	./scripts/components info
di-shell:
	./scripts/di --scope shell
verify-di:
	./scripts/di --test
core-test:
	cmake -S shared/core -B .biucing/core-test -DCMAKE_BUILD_TYPE=Release
	cmake --build .biucing/core-test
	ctest --test-dir .biucing/core-test --output-on-failure
test-native: doctor
	./scripts/test-native
verify: components-verify verify-di

.PHONY: build-device-tests
build-device-tests: doctor components-restore di-shell
	"$(HVIGOR)" assembleHap --mode module -p module={{HARMONY_MODULE_NAME}}@ohosTest

.PHONY: verify-di-types
verify-di-types: components-verify
	./scripts/di --test --test-compile

# Node is pinned by mise; DevEco supplies the reviewed SDK and build tools.
.PHONY: tools-install tools-doctor
tools-install:
	./scripts/tools install

tools-doctor:
	./scripts/tools doctor

.PHONY: ide-setup components-restore test-device device-info
ide-setup: doctor
	./scripts/harmony-env setup
components-restore: ide-setup
	./scripts/components resolve
	./scripts/harmony-env install
release-preflight release: doctor

device-info:
	./scripts/device-test --check
test-device: doctor
	./scripts/device-test

endif
