.PHONY: install lint lint/fix test run definitions docker/build clean

IMAGE ?= ocean-factory-worker

install:
	@if ! command -v poetry >/dev/null 2>&1; then \
		pip install --upgrade pip && pip install 'poetry>=2.0.0,<3.0.0'; \
	fi
	poetry lock --no-interaction
	poetry install --with dev --no-root

lint:
	poetry check
	poetry run mypy . --exclude '/\.venv/'
	poetry run ruff check .
	poetry run black --check .
	poetry run yamllint .

lint/fix:
	poetry run black .
	poetry run ruff check --fix .

test:
	poetry run pytest

# Ocean reads its configuration from the environment, so load .env first.
run:
	@set -a; if [ -f .env ]; then . ./.env; fi; set +a; poetry run ocean sail

# Writes what Port receives at startup to build/definitions. `ocean definitions export`
# exits 0 even when the integration fails to load, so check that each definition exists.
definitions:
	rm -rf build/definitions
	poetry run ocean definitions export . -o build/definitions
	@for name in actions factory-executor port-app-config port-app-config-ui spec; do \
		grep -q "\"$$name\"" build/definitions/manifest.json || { echo "Missing definition: $$name"; exit 1; }; \
	done

docker/build:
	docker build -t $(IMAGE) .

clean:
	rm -rf .venv .mypy_cache .pytest_cache .ruff_cache htmlcov dist build *.egg-info
	find . -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
