# Contributing

## Running locally

```bash
make install
cp .env.example .env
# fill in OCEAN__PORT__CLIENT_ID, OCEAN__PORT__CLIENT_SECRET
make run
```

Unit tests mock HTTP and do not need Port credentials:

```bash
make test
```

## Layout

| Path | Role |
|------|------|
| `factory/worker.py` | Customer file: implement `start()` (and optionally `run()`) |
| `factory/executor.py` | Dispatch-and-return, internal progress reports, abort |
| `factory/client.py` | Customer report subset + Port API auth |
| `actions/` | Ocean `AbstractExecutor`s, same shape as Devin / Claude |
| `.port/spec.json` | Kinds + `create` / `start` / `abort` + `factoryExecutor` feature schema (spec only; no runtime registration in this repo) |
| `.port/resources/port-app-config.yml` | Map onto `_agent` / `_agent_session` / `_pull_request` |

Optional runtime feature-schema upsert (not implemented here): `POST /v1/integration/:integration_id/runtime-feature-schema/factory-executor/:identifier` — do not use `PUT`. See [docs/README.md](docs/README.md).

Do not add a second finish path. The Ocean action return is `{dispatched, session}`;
the factory try closes only via `task.report(outcome=...)`.
