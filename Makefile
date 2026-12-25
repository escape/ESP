# ESP — Epistemic Sovereignty Protocol
#
# One obvious entry point. Everything here works offline except `serve`
# and `docker-up`, which bind a port.

PYTHON ?= python3
VENV   ?= .venv
BIN    := $(VENV)/bin
ESPCTL := $(BIN)/espctl

.DEFAULT_GOAL := help

.PHONY: help install test lint serve verify demo docker-build docker-up clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

install: ## Create .venv and install esp with dev dependencies
	$(PYTHON) -m venv $(VENV)
	$(BIN)/pip install --upgrade pip
	$(BIN)/pip install -e ".[dev]"

test: ## Run the test suite
	$(BIN)/pytest

serve: ## Run the API + dashboard on http://127.0.0.1:8000
	$(ESPCTL) serve --host 127.0.0.1 --port 8000

verify: ## Verify the demo ledger offline against the demo public key
	$(ESPCTL) ledger verify data/demo/ledger.jsonl \
		--public-key data/demo/esp-dev.pub

demo: ## Validate, policy-check and hash the sample records
	$(ESPCTL) validate data/samples/example_ad.json
	$(ESPCTL) validate data/samples/example_audit.json --schema audit
	$(ESPCTL) policy data/samples/example_ad.json
	$(ESPCTL) hash data/samples/example_ad.json

docker-build: ## Build the single ESP container
	docker compose -f infra/docker/compose.yml build

docker-up: ## Run the ESP container on port 8000
	docker compose -f infra/docker/compose.yml up

clean: ## Remove build artefacts and the local database
	rm -rf $(VENV) .pytest_cache esp.egg-info build dist
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
	rm -f esp.db
