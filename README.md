# Ocean factory worker example

Cookie-cutter [Port Ocean](https://github.com/port-labs/ocean) integration that runs as a Software Factory executor, the same product shape as **Devin** and **Claude managed agents**:

- Kinds `agent` / `session` mapped onto system blueprints `_agent` / `_agent_session` (cost, tokens, model, prompt, session url).
- Actions `create` (provision an agent), `start` (create or continue a session), `abort` (cancel).
- Ocean `start` return is **dispatch-and-return** `{ dispatched, sessionId, url }`. Liveness uses worker-internal `report(progress=…)`; Port does not invoke a heartbeat action. The factory try finishes only via `POST /v1/factory/work-items/:id/report` using the integration’s Port API credentials (same client id/secret as the rest of the Ocean install).

Repo name `placeholder-name` is temporary.

## Getting started with Claude Code

From the repo root (after `make install`):

```bash
claude "Read .cursor/skills/factory-worker/SKILL.md and README.md, run make test, then wire ExampleWorker.run in factory/worker.py to call task.report when mock work completes. Keep Ocean actions and factory.client unchanged."
```

That prompt should leave you with a passing cookie-cutter and a clear place to swap the mock for your agent.

## Layout

```
factory/worker.py      # implement start() / run() here
factory/executor.py    # dispatch, internal progress reports, abort
factory/golden_path.py # create action provisioning (optional golden path)
factory/client.py      # customer report subset
factory/examples/      # polling vs webhook live-status patterns
actions/               # AbstractExecutor, same pattern as Devin / Claude
docs/README.md         # MCP + execution identity setup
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
  "executor": "external_worker",
  "executor_settings": {
    "installation_id": "acme-agents",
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

`installation_id` is the Ocean installation id (`OCEAN__INTEGRATION__IDENTIFIER`). Omit it when the org has exactly one factory-capable install. Stage differences go in `config` + instructions, not extra action names.

## Factory executor feature schema

The `factoryExecutor` block in `.port/spec.json` declares the Software Factory contract (`settingsSchema`, Ocean action names, `continueOn`, and so on) for the integration **definition** when you publish or install it.

**This cookie-cutter does not** register that feature schema at runtime. There is no Port API call in `main.py` or elsewhere; Port uses the spec for typical Ocean installs.

If you register or refresh the feature schema against a **live** installation yourself (for example when `settingsSchema` is generated at startup), upsert with:

```http
POST /v1/integration/:integration_id/runtime-feature-schema/factory-executor/:identifier
```

Use the Ocean installation id for `:integration_id` and a stable slug for `:identifier` (for example `ocean-factory-worker`, matching `defaultInstallationId` when that fits). Send the same JSON shape as the `factoryExecutor` object in `.port/spec.json`. Prefer **POST** over the legacy **PUT** on that path: POST upserts, so re-running against an existing schema does not error.

## Actions

| Action | Behavior |
|--------|----------|
| `create` | Provision a factory agent (Port golden-path self-service action when `agentGoldenPathIdentifier` is set). Upserts `_agent`. Same shape as Claude `create_agent`. |
| `start` | Parse `factory.task/v1`, open or continue a session (`session.continue`), return `{dispatched, sessionId, url}` immediately, run the agent off this Ocean integration. |
| `abort` | Cancel the live session (Devin `terminate_session` / Claude `cancel_session`). |

Continue is **not** a separate send action: a new `start` with `session.continue` is the follow-up, matching factory `needs_info` / failed retries.

## Catalog

On resync and after `start` / `create`, the integration upserts:

- `_agent` identifier `external_worker:<id>` — model, instructions (prompt), url
- `_agent_session` identifier `external_worker:<id>` — provider_status, tokens, cost_usd, relation to the agent
- `_pull_request` identifier `<provider>:<repository>#<number>` when sessions report PRs (mock worker, polling, or webhooks)

Mapped `_pull_request` properties: `provider`, `repository`, `number`, `url`, `provider_status`, `source_branch`, `target_branch`, `created_at`, plus entity `title` from the vendor `title` field (not a blueprint property). This integration does **not** set the `work_item` relation on `_pull_request`; the factory links PRs to work items from reported URLs.

Sessions link to PRs through `_agent_session.pull_request_urls` (URLs your vendor returns on the session). Populate that list while merging vendor session rows in `factory/examples/polling_live_status.py` or `factory/examples/webhook_live_status.py`; resync then upserts matching `_pull_request` entities.

`provider: external_worker` is not in Port’s built-in `AGENT_PROVIDERS` enum yet; the UI still shows the entities (unknown provider). Do not duplicate the system blueprints in `blueprints.json`.

Live status: default **polling** resync (`factory/examples/polling_live_status.py`); optional **webhooks** (`factory/examples/webhook_live_status.py`).

## MCP and execution identity

See [docs/README.md](docs/README.md). Port does not auto-connect MCP for your agent; you configure execution identity, Port MCP, and GitHub MCP in the org and inject the minted token into your runtime.

## Tests

```bash
make test
```

HTTP to the factory report API is mocked (`pytest-httpx`). Live credentials are only for `make run`.

## Fill in a real agent

See [`.cursor/skills/factory-worker/SKILL.md`](.cursor/skills/factory-worker/SKILL.md). Replace `ExampleWorker.run` in `factory/worker.py` and keep `task.report(outcome=..., usage=..., session=...)` as the only finish path.