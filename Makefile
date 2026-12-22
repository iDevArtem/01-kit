export NEXT_TELEMETRY_DISABLED := 1
WEB := $(wildcard apps/web/package.json)
IMAGE ?= $(shell python3 -c 'import json; print(json.load(open("product.json"))["slug"])')
BACKEND = cd backend && PYTHONPATH=src .venv/bin/python
PYTHON_SOURCES := backend kit $(wildcard tools/test_kit.py)
.PHONY: setup install dev migrate stop status api check test test-api test-ui build signup-code config
setup: install
	$(MAKE) migrate

install:
	uv sync --project backend --locked
ifneq ($(WEB),)
	pnpm install --frozen-lockfile
endif

dev migrate stop status signup-code config doctor user seed logs backup restore-check restore monitor:
	$(BACKEND) dev.py $@

api:
	$(BACKEND) -m product.openapi
ifneq ($(WEB),)
	pnpm api:generate
endif

check:
	backend/.venv/bin/ruff check $(PYTHON_SOURCES)
	backend/.venv/bin/ruff format --check $(PYTHON_SOURCES)
	$(BACKEND) -m product.openapi --check
ifneq ($(WEB),)
	pnpm api:check
	pnpm typecheck
endif

test: test-api $(if $(WEB),test-ui)

test-api:
	$(BACKEND) -m pytest -q

test-ui:
	pnpm test

ifneq ($(WEB),)
build:
	pnpm build
else
build:
	$(BACKEND) -m compileall -q src migrations
endif

.PHONY: jobs
jobs:
	$(BACKEND) dev.py jobs $(ARGS)

.PHONY: restart doctor user seed logs backup restore-check restore monitor build-web build-api build-worker images
restart: stop
	$(MAKE) dev

build-web:
	docker build -f apps/web/Dockerfile --target web -t $(IMAGE)-web:local .

build-api build-worker:
	docker build -f backend/Dockerfile --target $(@:build-%=%) -t $(IMAGE)-$(@:build-%=%):local .

images: build-api build-worker $(if $(WEB),build-web)

ifneq ($(wildcard template.toml),)
.PHONY: release
release:
	./kit release

.PHONY: test-kit
test-kit:
	python3 tools/test_kit.py
endif
