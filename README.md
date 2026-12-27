# Ocean factory worker example

Cookie-cutter [Port Ocean](https://github.com/port-labs/ocean) integration that runs Software Factory stages on your own agent, built on the Ocean 1.0.0 Factory Executor SDK.

- A `FactoryExecutor` tells Port which actions start, resume and cancel a try, and which settings a stage can set.
- Kinds `agent`, `session` and `pull_request` map onto the system blueprints `_agent`, `_agent_session` and `_pull_request`.
- The default agent is a deterministic mock, so tests and local runs need no paid LLM.

Repo name `placeholder-name` is temporary.

## Layout

```
integration.py             # action_executors and factory_executor
actions/                   # create, start and abort executors
factory/worker.py          # your agent: implement start() and run()
factory/inputs.py          # stage settings and start inputs
factory/session_runner.py  # background sessions, progress reports, abort
factory/client.py          # factory report API
factory/catalog.py         # in-memory agents, sessions and pull requests
factory/golden_path.py     # optional Port action that provisions agents
factory/examples/          # polling and webhook live status
main.py                    # resync handlers
.port/spec.json            # kinds and installation configuration
.port/resources/           # mapping onto the system blueprints
```

## Run it

You need Python 3.12 and Port credentials.

```bash
make install
cp .env.example .env   # set OCEAN__PORT__CLIENT_ID and OCEAN__PORT__CLIENT_SECRET
make run
```

Or with Docker: `docker build -t ocean-factory-worker . && docker run --env-file .env -p 8000:8000 ocean-factory-worker`.

| Variable | Notes |
|----------|-------|
| `OCEAN__PORT__CLIENT_ID`, `OCEAN__PORT__CLIENT_SECRET` | Machine credentials. Ocean skips actions for personal tokens. |
| `OCEAN__PORT__BASE_URL` | `https://api.getport.io` or your region. |
| `OCEAN__INTEGRATION__IDENTIFIER` | Installation id that factory stages point at. |
| `OCEAN__ACTIONS_PROCESSOR__ENABLED` | `true`, so the install claims factory runs. |
| `OCEAN__EVENT_LISTENER__TYPE` | `POLLING` |
| `OCEAN__SCHEDULED_RESYNC_INTERVAL` | Minutes between resyncs. |

## What Ocean publishes

On startup Ocean sends this install's definitions to Port, including the factory executor and the actions' input schemas. Nothing is registered by hand. The sync runs only when your org has the `FACTORY_CUSTOM_EXECUTORS` feature flag.

To see what gets published:

```bash
poetry run ocean definitions export . -o dist/definitions
```

The factory executor comes from `integration.py`:

```python
factory_executor = FactoryExecutor(
    title="Ocean factory worker",
    start=StartExecutor,
    cancel=AbortExecutor,
    settings=StageSettings,
    instructions="If you opened a pull request, report its URL as artifacts.pr_url.",
)
```

There is no `resume`, so Port resumes a session by running `start` again with its `sessionId`.

## Point a factory stage at this install

```json
{
  "identifier": "fix",
  "executor": "external_worker",
  "executor_settings": {
    "installation_id": "acme-agents",
    "config": { "agentId": "example-worker", "model": "fast" }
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

Each key in `config` arrives as its own `start` input, next to `prompt`, `sessionId` and `task`. `apiToken` is a sensitive setting: Port sends it encrypted and Ocean decrypts it before the executor runs.

## Actions

| Action | Behavior |
|--------|----------|
| `start` | Opens or continues a session, returns `{sessionId, url}` and completes the run. The work goes on in the background. |
| `abort` | The factory's cancel: stops the live session and closes the try. |
| `create` | Adds an agent that a stage can select with `agentId`. Calls your golden path action when `agentGoldenPathIdentifier` is set. |

Completing the `start` run is not the outcome of the try. The try ends only when the worker reports `outcome` to `POST /v1/factory/work-items/:id/report`, with the usage and artifacts such as `pr_url`. While `run()` works, the runner sends a progress report every `heartbeat_seconds` and stops the work once Port answers `open: false`.

## Catalog

| Blueprint | Identifier |
|-----------|------------|
| `_agent` | `external_worker:<id>` |
| `_agent_session` | `external_worker:<id>`, related to its agent |
| `_pull_request` | `github:<repository>#<number>` |

`create`, `start` and `abort` upsert their agent and session right away. Later changes, such as the final status and pull requests, arrive on the next resync, or immediately with webhooks (`factory/examples/webhook_live_status.py`). If your platform has no webhooks, see `factory/examples/polling_live_status.py`.

Sessions, agents and pull requests live in memory, so a restart forgets them. Replace `factory/catalog.py` with your platform's APIs.

The factory links pull requests to work items from the reported URLs, so this integration does not set the `work_item` relation. `external_worker` is not one of Port's built-in agent providers, so the UI shows it as an unknown provider.

## Use your own agent

Implement `start()` and `run()` in `factory/worker.py`. [The factory-worker skill](.cursor/skills/factory-worker/SKILL.md) walks through it, and [docs/README.md](docs/README.md) covers MCP and execution identity.

```bash
claude "Read .cursor/skills/factory-worker/SKILL.md and README.md, then wire ExampleWorker to my agent platform and run make test."
```

## Tests

```bash
make test
make lint
```
