.PHONY: install lint lint/fix run test clean

install:
	@if ! command -v poetry >/dev/null 2>&1; then \
		pip install --upgrade pip && pip install 'poetry>=2.0.0,<3.0.0'; \
	fi
	poetry install --with dev --no-root

lint:
	poetry check
	poetry run mypy . --exclude '/\.venv/' --exclude '/tests/'
	poetry run ruff check .
	poetry run black --check .
	poetry run yamllint .

lint/fix:
	poetry run black .
	poetry run ruff check --fix .

run:
	poetry run ocean sail

test:
	poetry run pytest -n auto

clean:
	rm -rf .venv .mypy_cache .pytest_cache .ruff_cache htmlcov dist build *.egg-info
	find . -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
