# Ocean factory worker example

Cookie-cutter [Port Ocean](https://github.com/port-labs/ocean) integration that runs as a Software Factory executor, the same product shape as **Devin** and **Claude managed agents**:

- Kinds `agent` / `session` mapped onto system blueprints `_agent` / `_agent_session` (cost, tokens, model, prompt, session url).
- Actions `start` (create or continue a session), `heartbeat`, `abort` (cancel).
- Ocean action return is **dispatch-and-return** `{ dispatched, session }`. The factory try finishes only via `POST /v1/factory/work-items/:id/report` with the per-try JWT on `factory.task/v1`.

Repo name `placeholder-name` is temporary.

## Layout

```
factory/worker.py      # implement start() / run() here
factory/executor.py    # dispatch, heartbeat, abort
factory/client.py      # customer report subset
actions/               # AbstractExecutor, same pattern as Devin / Claude
.port/spec.json
.port/resources/port-app-config.yml
```

The default `run()` is a deterministic mock agent (no paid LLM) so `make test` works without credentials.

## Local run (real Port credentials)

```bash
make install
cp .env.example .env
```

Set:

| Variable | Notes |
|----------|--------|
| `OCEAN__PORT__CLIENT_ID` / `OCEAN__PORT__CLIENT_SECRET` | Nested form. Ocean does **not** read `OCEAN_PORT_*`. |
| `OCEAN__PORT__BASE_URL` | `https://api.getport.io` or your region. |
| `OCEAN__INTEGRATION__IDENTIFIER` | Installation id. Point the factory stage at this same value. |
| `OCEAN__ACTIONS_PROCESSOR__ENABLED` | `true` |
| `OCEAN__EVENT_LISTENER__TYPE` | `POLLING` |

```bash
make run
```

Or: `docker build -t ocean-factory-worker . && docker run --env-file .env -p 8000:8000 ocean-factory-worker`.

## Point a factory stage at this install

```json
{
  "identifier": "fix",
  "executor": "ocean_worker",
  "executor_settings": {
    "worker": "acme-agents",
    "config": { "model": "fast", "playbook": "default" }
  },
  "instructions": "Open a PR that fixes …",
  "checkpoints": [
    {
      "identifier": "pr_required",
      "type": "schema",
      "schema": {
        "properties": { "pr_url": { "type": "string", "format": "url" } },
        "required": ["pr_url"]
      }
    }
  ]
}
```

`worker` is the Ocean installation id (`OCEAN__INTEGRATION__IDENTIFIER`). Omit it when the org has exactly one factory-capable install. Stage differences go in `config` + instructions, not extra action names.

## Actions

| Action | Behavior |
|--------|----------|
| `start` | Parse `factory.task/v1`, open or continue a session (`session.continue`), return `{dispatched, session}` immediately, run the agent off the Ocean worker. |
| `heartbeat` | Progress report / liveness. `open: false` stops the loop. |
| `abort` | Cancel the live session (Devin `terminate_session` / Claude `cancel_session`). |

Continue is **not** a separate send action: a new `start` with `session.continue` is the follow-up, matching factory `needs_info` / failed retries.

## Catalog

On resync and after `start`, the integration upserts:

- `_agent` identifier `ocean_worker:<id>` — model, instructions (prompt), url
- `_agent_session` identifier `ocean_worker:<id>` — provider_status, tokens, cost_usd, relation to the agent

`provider: ocean_worker` is not in Port’s built-in `AGENT_PROVIDERS` enum yet; the UI still shows the entities (unknown provider). Do not duplicate the system blueprints in `blueprints.json`.

## Tests

```bash
make test
```

HTTP to the factory report API is mocked (`pytest-httpx`). Live credentials are only for `make run`.

## Fill in a real agent

See [`.cursor/skills/factory-worker/SKILL.md`](.cursor/skills/factory-worker/SKILL.md). Replace `ExampleWorker.run` in `factory/worker.py` and keep `task.report(outcome=..., usage=..., session=...)` as the only finish path.
