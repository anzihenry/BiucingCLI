SHELL := /bin/zsh
HVIGOR ?= hvigorw

APP_NAME={{PROJECT_NAME}}
WORKTREE_ROOT ?= $(shell git rev-parse --show-toplevel 2>/dev/null || pwd)
WORKTREE_LABEL ?= $(shell basename "$(WORKTREE_ROOT)" | tr '[:upper:]' '[:lower:]' | tr -cs 'a-z0-9' '-' | sed 's/^-//; s/-$$//')
WORKTREE_ID ?= $(shell printf '%s' "$(WORKTREE_ROOT)" | shasum | cut -c1-8)
WORKTREE_SLUG ?= $(APP_NAME)-$(WORKTREE_ID)
HVIGOR_HOME ?= $(WORKTREE_ROOT)/.hvigor/worktree/$(WORKTREE_ID)
OHPM_HOME ?= $(WORKTREE_ROOT)/.ohpm/worktree/$(WORKTREE_ID)
OH_MODULES_DIR ?= $(WORKTREE_ROOT)/oh_modules
MODULE_BUILD_DIR ?= $(WORKTREE_ROOT)/{{HARMONY_MODULE_NAME}}/build
LOCAL_PROPERTIES ?= $(WORKTREE_ROOT)/local.properties
DEBUG_BUNDLE_SUFFIX ?= .$(WORKTREE_ID)
EFFECTIVE_DEBUG_BUNDLE_NAME ?= {{BUNDLE_NAME}}$(DEBUG_BUNDLE_SUFFIX)
HVIGOR_PROPS := -p module={{HARMONY_MODULE_NAME}} -p biucing.worktree.id=$(WORKTREE_ID) -p biucing.worktree.bundleSuffix=$(DEBUG_BUNDLE_SUFFIX)

export HVIGOR_HOME
export OHPM_HOME
export BIUCING_HARMONY_DEBUG_BUNDLE_SUFFIX := $(DEBUG_BUNDLE_SUFFIX)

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

test:
	./scripts/test

build: components-verify di-shell
	$(HVIGOR) assembleHap --mode module $(HVIGOR_PROPS)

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
	$(HVIGOR) clean

open:
	open -a "DevEco Studio" .

worktree-info:
	@printf '%s\n' "Project: {{PROJECT_NAME}}"
	@printf '%s\n' "Worktree root: $(WORKTREE_ROOT)"
	@printf '%s\n' "WORKTREE_LABEL: $(WORKTREE_LABEL)"
	@printf '%s\n' "WORKTREE_ID: $(WORKTREE_ID)"
	@printf '%s\n' "WORKTREE_SLUG: $(WORKTREE_SLUG)"
	@printf '%s\n' "HVIGOR_HOME: $(HVIGOR_HOME)"
	@printf '%s\n' "OHPM_HOME: $(OHPM_HOME)"
	@printf '%s\n' "oh_modules: $(OH_MODULES_DIR)"
	@printf '%s\n' "Module build dir: $(MODULE_BUILD_DIR)"
	@printf '%s\n' "local.properties: $(LOCAL_PROPERTIES)"
	@printf '%s\n' "Debug bundle suffix: $(DEBUG_BUNDLE_SUFFIX)"
	@printf '%s\n' "Diagnostic debug bundle name: $(EFFECTIVE_DEBUG_BUNDLE_NAME)"
	@printf '%s\n' "Debug bundle rewriting: deferred; AppScope/app.json5 stays stable by default."

worktree-doctor:
	@printf '%s\n' "Checking HarmonyOS worktree isolation..."
	@test -n "$(WORKTREE_ID)" || (printf '%s\n' "WORKTREE_ID is empty" && exit 1)
	@case "$(HVIGOR_HOME)" in "$(WORKTREE_ROOT)"/*) ;; *) printf '%s\n' "HVIGOR_HOME should stay inside this worktree: $(HVIGOR_HOME)"; exit 1;; esac
	@case "$(OHPM_HOME)" in "$(WORKTREE_ROOT)"/*) ;; *) printf '%s\n' "OHPM_HOME should stay inside this worktree: $(OHPM_HOME)"; exit 1;; esac
	@if [ -f "$(LOCAL_PROPERTIES)" ]; then printf '%s\n' "local.properties is local to this worktree and must remain untracked."; else printf '%s\n' "local.properties is absent; make release requires local signing material."; fi
	@printf '%s\n' "Debug identity check: make worktree-debug-identity"
	@printf '%s\n' "HarmonyOS worktree isolation looks ready."

worktree-debug-identity:
	@printf '%s\n' "HarmonyOS debug identity status"
	@printf '%s\n' "Base bundle name: {{BUNDLE_NAME}}"
	@printf '%s\n' "Debug bundle suffix: $(DEBUG_BUNDLE_SUFFIX)"
	@printf '%s\n' "Diagnostic debug bundle name: $(EFFECTIVE_DEBUG_BUNDLE_NAME)"
	@printf '%s\n' "Hvigor properties: biucing.worktree.id=$(WORKTREE_ID), biucing.worktree.bundleSuffix=$(DEBUG_BUNDLE_SUFFIX)"
	@printf '%s\n' "Status: bundle rewriting is deferred until the DevEco/hvigor app metadata hook is verified."
	@printf '%s\n' "AppScope/app.json5 remains the source of truth for bundleName."

clean-worktree:
	rm -rf "$(HVIGOR_HOME)" "$(OHPM_HOME)" "$(MODULE_BUILD_DIR)" build .biucing/release

help:
	@printf '%s\n' "Common commands:" "  make bootstrap  Prepare project dependencies and tooling" "  make doctor     Check the local environment" "  make lint       Run static checks" "  make test       Run automated tests" "  make verify     Run the template quality gate" "  make build      Build the project" "  make clean      Remove generated build state" "  make help       Show this command contract"

.PHONY: components-bootstrap components-verify components-info di-shell verify-di core-test test-native
components-bootstrap:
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
test-native:
	./scripts/test-native
verify: components-verify verify-di

.PHONY: build-device-tests
build-device-tests: components-verify di-shell
	$(HVIGOR) assembleHap --mode module -p module={{HARMONY_MODULE_NAME}}@ohosTest

.PHONY: verify-di-types
verify-di-types: components-verify
	./scripts/di --test --test-compile

# Host tools are optional for Docker workflows; no shell activation is needed.
.PHONY: tools-install tools-doctor
tools-install:
	./scripts/tools install

tools-doctor:
	./scripts/tools doctor
