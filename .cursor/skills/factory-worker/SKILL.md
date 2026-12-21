---
name: factory-worker
description: Fork this Ocean factory worker and fill start/run so it executes factory tasks like Devin and Claude managed agents.
---

# Ocean factory worker

This repo is a cookie-cutter **Ocean integration** that behaves like the Devin and Claude managed-agent executors, for Port Software Factory.

Customers should feel they are looking at another AI executor: kinds `agent` / `session` on `_agent` / `_agent_session`, actions that create/provision an agent, start or continue a session, abort, and report usage. Finish is **only** `POST /v1/factory/work-items/:id/report`.

## What to edit

Implement `ExampleWorker.start` (and optionally `run`) in `factory/worker.py`. Leave Ocean action executors and `factory/client.py` alone.

```python
class ExampleWorker(FactoryExecutor):
    async def start(self, task: Task) -> Session:
        # Open or continue a session. Return in seconds.
        # Continue when task.continue_session_id is set (needs_info / failed retry).
        ...

    async def run(self, task: Task, session: Session) -> None:
        # Agent loop. Replace the mock. Finish only with:
        await task.report(
            outcome="success",
            artifacts={"pr_url": pr_url},
            usage={"input_tokens": 12, "output_tokens": 4, "cost_usd": 0.0},
            session=session,
        )
```

`start` must not wait for the work to finish. `FactoryExecutor.dispatch` runs `run` in the background and sends worker-internal progress reports until `open: false` or `run` returns.

## Factory task envelope

Read `task.prompt` and/or `task.inputs` / `task.expected_output`. Branch on `task.stage.config` keys (e.g. `model`, `playbook`) — not extra Ocean action names.

Continue: `task.session.continue` JSON / `task.continue_session_id` in Python.

The envelope field `report` is `task.reporting` in Python (`url`, `heartbeat_seconds`). `await task.report(...)` POSTs to `url` with the Ocean install’s Port API credentials.

## Report (customer subset only)

Allowed: `stage_run`, `outcome`, `artifacts`, `progress`, `reason`, `questions`, `to`, `retry`, `usage`, `session`.

Never send: `final`, `timed_out`, `error`, `output`, `claude_session`, `devin_session`, `custom_run`, `work_item`, `responded_by`, `executor_url` (use `session.url`).

Outcomes: `success`, `failed`, `needs_info`, `changes_requested`, `error`. Unhandled exceptions already report `error` with `retry=True`.

HTTP: 200 accepted (`open: false` → stop); 422 checkpoints failed → fix artifacts and report again; 409 → client retries with backoff.

## Ocean actions (already registered)

| Action | Same role as |
|--------|----------------|
| `create` | Claude `create_agent` (optional Port golden-path self-service) |
| `start` | Devin `create_session` / Claude `trigger_agent` (continue via `session.continue`) |
| `abort` | Devin `terminate_session` / Claude `cancel_session` — tags new sessions with `metadata.port_factory_stage_run` (swap for your vendor’s tag/label field) and lists the provider API when the session is not in memory |

`start` returns `{dispatched: true, sessionId, url}` and completes the Ocean run. That is not the factory try outcome. There is **no** Port-invoked heartbeat action; progress is `report(progress=…)` inside the worker.

## Catalog

Resync kinds `agent`, `session`, and `pull_request`. Mapping writes `_agent` / `_agent_session` with identifier `external_worker:<id>`, plus model, instructions (prompt), url, tokens, cost. PRs map to `_pull_request` (`<provider>:<repo>#<number>`); link sessions via `pull_request_urls`, not `work_item` on the PR entity. Do not ship copies of the system blueprints in `blueprints.json`.

Swap `factory/catalog.py` for your vendor list APIs in `main.py` resync handlers. See `factory/examples/` for polling vs webhook live status.

## Deploy

1. `OCEAN__PORT__CLIENT_ID` / `OCEAN__PORT__CLIENT_SECRET` (nested form, not `OCEAN_PORT_*`).
2. `OCEAN__INTEGRATION__IDENTIFIER` = the installation id.
3. `OCEAN__ACTIONS_PROCESSOR__ENABLED=true`.
4. Factory stage: `executor: external_worker`, `executor_settings: { "installation_id": "<installation id>", "config": { "model": "fast" } }`.
5. MCP: read `docs/README.md` — execution identity and MCP are customer-configured.

On startup, `main.py` upserts `settingsSchema` via `POST /v1/integrations/:integration_id/runtime-definition-schema/factory-executor/ocean-factory-worker` (see `factory/runtime_definition_schema.py`). Port keys definitions by `(integrationType, version)`; S3 native definitions take precedence over MongoDB.