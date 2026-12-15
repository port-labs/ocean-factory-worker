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
| `factory/client.py` | Customer report subset + JWT |
| `actions/` | Ocean `AbstractExecutor`s, same shape as Devin / Claude |
| `.port/spec.json` | Kinds + `create` / `start` / `abort` + `factoryExecutor` overlay |
| `.port/resources/port-app-config.yml` | Map onto `_agent` / `_agent_session` |

Do not add a second finish path. The Ocean action return is `{dispatched, session}`;
the factory try closes only via `task.report(outcome=...)`.
