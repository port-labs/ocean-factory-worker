# Ocean factory worker

A template for running [Port software factory](https://docs.port.io/factory-lines/overview) stages on your own agent platform. It is a [Port Ocean](https://ocean.port.io) integration built on the Ocean 1.x Factory Executor SDK.

Fork it, connect your platform in one file, and deploy:

- Port dispatches stages to your agents, and your integration reports progress and outcomes back.
- Your agents, sessions and pull requests show up on the `_agent` / `_agent_session` / `_pull_request` system blueprints (`provider: external_agent` on catalog entities; factory stages still use `executor: external_worker`).
- No inbound network access is needed: the integration polls Port for work.

It ships with a mock agent, so you can run the whole flow before you write any code or pay for an LLM.

### Prompt: build a private factory executor from this repo

Paste the block below into your coding agent when you fork this repository and want a production-ready **custom Ocean factory executor** (private integration, self-hosted).

```text
You are implementing a Port software factory external_worker using port-labs/ocean-factory-worker.

Goals:
1. Keep Ocean 1.x (port_ocean from pyproject.toml). Run with Python 3.12 or 3.13, POLLING, and OCEAN__ACTIONS_PROCESSOR__ENABLED=true.
2. Implement factory/worker.py: start() returns quickly; run() does the work; platform APIs in list_sessions/list_agents if not in-memory.
3. Do not finish factory tries inside the start action — only via factory report (factory/client.py pattern).
4. Map resync to Port system blueprints in .port/resources/port-app-config.yml:
   - _agent and _agent_session with provider "external_agent", identifiers "external_agent:" + external id, session provider_status one of running|idle|ended|failed|cancelled.
   - Optional _pull_request for GitHub PR URLs.
5. Stage settings in factory/inputs.py + FactoryExecutor on integration.py; sensitive tokens via sensitive_field() and Port org secret names in stage config.
6. Fork deploy: cp .env.example .env, set Port client credentials and OCEAN__INTEGRATION__IDENTIFIER; factory line stages use executor external_worker and matching installation_id.

Deliver: working worker, tests pass (make test), and a factory line stage that completes a try with outcome success.
```

> **Hands-on walkthrough:** [example factory line and step-by-step guide](examples/factory-line/README.md) — Docker, credentials, create the line, run a work item.

## How it works

```mermaid
sequenceDiagram
  participant Port as Port factory
  participant Integration as This integration
  participant Agent as Your agent platform

  Port->>Integration: start (prompt, stage settings, task)
  Integration->>Agent: open or continue a session
  Integration-->>Port: session ID and link
  loop While the agent works
    Integration->>Port: progress report
  end
  Integration->>Port: outcome and artifacts
  opt The work item is cancelled or taken over
    Port->>Integration: abort (session ID)
    Integration->>Agent: stop the session
  end
```

## Quickstart

You need:

- Python 3.12 or 3.13
- A Port organization with the [software factory](https://docs.port.io/factory-lines/overview) enabled.
- A Port [client ID and secret](https://docs.port.io/platform-administration/secrets-management/port-secrets/). Ocean skips actions when it runs with a personal token.

```bash
make install           # resolves port-ocean from pyproject.toml (no committed lockfile)
cp .env.example .env   # Port client ID/secret + factory defaults (polling, actions processor)
make test              # no credentials needed
make run
```

The catalog now has an agent named **Example factory worker** (`external_agent:example-worker`). Point a stage at it, create a work item, and the mock agent reports success with a placeholder pull request (`https://github.com/example/repo/pull/1`).

## Configure a factory stage

A stage runs on this integration when its `executor` is `external_worker`. The [example factory line](examples/factory-line/line.json) has two such stages:

```json
"executor": "external_worker",
"executor_settings": {
  "installation_id": "acme-agents",
  "config": {
    "agentId": "example-worker",
    "model": "fast",
    "apiToken": "MY_AGENT_PLATFORM_TOKEN"
  }
}
```

- `installation_id` is your `OCEAN__INTEGRATION__IDENTIFIER`.
- `config` holds the stage settings defined in [`factory/inputs.py`](factory/inputs.py). Each one reaches your agent as an input of the same name.
- `apiToken` is sensitive, so on a stage it is the **name of a [Port organization secret](https://docs.port.io/platform-administration/secrets-management/port-secrets/)**, not the token itself. Port sends the secret's value encrypted, and Ocean decrypts it for your code. Leave it out if your platform needs no token.

## Connect your agent platform

Everything specific to your platform lives in [`factory/worker.py`](factory/worker.py). Replace the body of each `ExampleWorker` method:

| Method | What it does |
| --- | --- |
| `start()` | Open a session, or continue `inputs.sessionId`. Return within seconds. |
| `run()` | Wait for the agent, then report the outcome. |
| `terminate()` | Stop a session. Must succeed if the session already stopped. |
| `create_agent()` | Create an agent that stages can select. |
| `fetch_sessions()` | Optional: return session status and usage on each resync. |

`run()` ends a try with a single report:

```python
await report_work_item(
    inputs.task,
    Report(outcome="success", artifacts={"pr_url": pull_request_url}),
)
```

- Only a report with an `outcome` ends the try: `success`, `failed`, `needs_info` (with `questions`) or `changes_requested` (with `reason` and optionally `to`).
- `artifacts` must satisfy the stage's checkpoints. If they don't, `report_work_item` raises `CheckpointFailed` with Port's explanation. Fix them and report again while the try is open; an uncaught `CheckpointFailed` ends the try as a failure that Port can retry.
- Progress reports are sent for you. When Port answers that the try is closed, the session is terminated.
- If `run()` raises, the try is reported as `failed` with `retry=True`.
- Reports don't carry token usage or cost: record them on the session (`input_tokens`, `output_tokens`, `cost_usd`), and they reach the `_agent_session` entity.

[`.cursor/skills/factory-worker/SKILL.md`](.cursor/skills/factory-worker/SKILL.md) gives a coding agent the same guidance, so you can ask it to do the wiring. To give your agent access to Port and GitHub tools, see [MCP and execution identity](docs/README.md).

## Actions

| Action | What it does |
| --- | --- |
| `start` | Opens or continues a session, returns `{sessionId, url}` and completes the run. The work goes on in the background. |
| `abort` | Stops a session after the factory cancels a try or a person takes it over. The try is already closed, so nothing is reported. |
| `create` | Creates an agent that a stage can select with `agentId`. |

The factory resumes a session by running `start` again with its `sessionId`. A successful `start` run means the session was dispatched, not that the work is done.

### Create agents through a golden path

Set `agentGoldenPathIdentifier` to have `create` run one of your Port self-service actions instead of `create_agent()`, so agents are provisioned the way your organization provisions everything else. The action must:

- accept `name`, `model`, `instructions` and any extra `config` keys as inputs;
- use a webhook backend with **Synchronized** turned on, so Port keeps the webhook's response;
- have the webhook answer with JSON that includes the new agent's ID: `{"agentId": "..."}`.

## Live status

The integration updates the catalog when a session starts and ends. If your platform changes sessions on its own, such as adding usage or a pull request later, use either or both of:

- **Resync:** return rows from `fetch_sessions()` and set `OCEAN__SCHEDULED_RESYNC_INTERVAL`.
- **Webhooks:** set `webhookSigningSecret` and `OCEAN__BASE_URL`, then have your platform `POST` to `{OCEAN__BASE_URL}/integration/webhook`. Sign the raw body with HMAC-SHA256 and send it, in hex, in the `x-signature` header.

```json
{
  "session": {
    "id": "sess_123",
    "status": "ended",
    "usage": { "input_tokens": 1200, "output_tokens": 340, "cost_usd": 0.02 },
    "pull_requests": [{ "url": "https://github.com/acme/api/pull/42" }]
  }
}
```

Ocean answers `200` as soon as it queues a webhook. A bad signature is reported in the integration's log.

## Configuration

| Environment variable | Description |
| --- | --- |
| `OCEAN__PORT__CLIENT_ID`, `OCEAN__PORT__CLIENT_SECRET` | Port machine credentials. |
| `OCEAN__PORT__BASE_URL` | `https://api.port.io` (EU) or `https://api.us.port.io` (US). |
| `OCEAN__INTEGRATION__IDENTIFIER` | Installation ID that factory stages point at. |
| `OCEAN__EVENT_LISTENER__TYPE` | `POLLING` (default in `.env.example` and Docker Compose). |
| `OCEAN__ACTIONS_PROCESSOR__ENABLED` | `true` — **required** for factory runs (Ocean defaults to `false`). |
| `OCEAN__INITIALIZE_PORT_RESOURCES` | `true` on first install; set `false` later if you only want updates, not re-seeding. |
| `OCEAN__SCHEDULED_RESYNC_INTERVAL` | Minutes between resyncs. Optional. |
| `OCEAN__BASE_URL` | Public URL of the integration. Only needed for webhooks. |
| `OCEAN__INTEGRATION__CONFIG__SESSION_BASE_URL` | URL prefix for session and agent links. |
| `OCEAN__INTEGRATION__CONFIG__AGENT_GOLDEN_PATH_IDENTIFIER` | Self-service action that creates agents. Optional. |
| `OCEAN__INTEGRATION__CONFIG__WEBHOOK_SIGNING_SECRET` | Secret your platform signs webhooks with. Optional. |

The last three are declared in [`.port/spec.json`](.port/spec.json). Add your platform's own settings there, and read them with `ocean.integration_config["snake_case_name"]`.

## Deploy

Build and push an image from **your fork** (or your own CI). This repository does not publish container images.

**Docker**, with [`docker-compose.yml`](docker-compose.yml) and your `.env`:

```bash
docker compose up -d --build
```

The [example guide](examples/factory-line/README.md#2-run-the-integration) walks through the same flow.

**Kubernetes**, with [Port's Helm chart](https://github.com/port-labs/helm-charts/tree/main/charts/port-ocean):

```bash
docker build -t your-registry.example.com/acme/factory-worker:0.1.0 .
docker push your-registry.example.com/acme/factory-worker:0.1.0

helm repo add port-labs https://port-labs.github.io/helm-charts
helm upgrade --install factory-worker port-labs/port-ocean \
  --set port.clientId="$PORT_CLIENT_ID" \
  --set port.clientSecret="$PORT_CLIENT_SECRET" \
  --set port.baseUrl="https://api.port.io" \
  --set initializePortResources=true \
  --set integration.type="ocean-factory-worker" \
  --set integration.identifier="acme-agents" \
  --set integration.version="0.1.0" \
  --set integration.eventListener.type="POLLING" \
  --set actionsProcessor.enabled=true \
  --set scheduledResyncInterval=5 \
  --set imageRegistry="your-registry.example.com/acme" \
  --set image="factory-worker:0.1.0"
```

Put your settings under `integration.config` and your secrets under `integration.secrets`. For webhooks, expose the service and set `liveEvents.baseUrl`.

The image runs as a non-root user, works with a read-only root filesystem if `/tmp/ocean` is writable, and trusts CA certificates mounted in `/usr/local/share/ca-certificates`.

## Before production

The template keeps agents, sessions and pull requests **in memory** ([`factory/catalog.py`](factory/catalog.py)) and runs each session as a background task. That is enough to try it, with these consequences:

- **Run exactly one replica.** In the Helm chart, leave `actionsProcessor.worker` and `liveEvents.worker` disabled.
- **A restart loses running sessions.** Their tries get no more reports, and a resync can remove their entities from Port. `abort` still calls `terminate()` for them.
- **A resumed session starts fresh after a restart.**

For production, back the catalog with your platform's list APIs, and have `run()` able to pick a session up again from your platform.

Pull requests are linked to work items by the factory, from the URLs you report. Only GitHub pull request URLs are added to the catalog. Catalog agents and sessions use the `external_agent` provider on `_agent` / `_agent_session` (see Port `AGENT_PROVIDERS`).

## Project layout

```
factory/worker.py          Your agent platform. Start here.
factory/inputs.py          Stage settings.
factory/session_runner.py  Background sessions, progress reports and abort.
factory/client.py          Factory report API.
factory/catalog.py         Agents, sessions and pull requests.
factory/webhook.py         Live status from webhooks.
factory/golden_path.py     Agent creation through a self-service action.
actions/                   The create, start and abort actions.
integration.py             Registers the actions and the factory executor.
main.py                    Resync handlers and the webhook route.
.port/                     Integration spec and the mapping to Port's blueprints.
examples/factory-line/     Example factory line and the guide to run it.
```

## Development

```bash
make lint          # mypy, ruff, black, yamllint, poetry check (no lockfile in git; pin in your fork if needed)
make lint/fix
make test
make definitions   # what Port receives at startup, in build/definitions
make docker/build
```

CI runs the same checks on every pull request and smoke-tests a Docker build (no image publish). Factory rules for changes: a try ends only with a factory report that has an `outcome`; declare actions in `integration.py`, not in `.port/spec.json`.
