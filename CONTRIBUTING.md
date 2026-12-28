# Contributing

```bash
make install
make lint
make test
make definitions
```

Tests mock Port and need no credentials. To run the integration against Port, follow the [quickstart](README.md#quickstart).

## Releases

Note your change in `CHANGELOG.md`. Bump the version in `pyproject.toml` when you tag a release of your fork. Build and push the Docker image from your own pipeline or registry; CI here only smoke-tests the Dockerfile.

## Rules

- A try ends only with a factory report that has an `outcome`. Completing the `start` run means the session was dispatched, nothing more.
- Send Port credentials only to the Port API. Never to a URL that arrived in a run's inputs.
- Declare actions in code (`integration.py`), not in `.port/spec.json`.
