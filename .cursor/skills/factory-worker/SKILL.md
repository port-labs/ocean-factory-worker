---
name: factory-worker
description: Fork this Ocean factory worker and connect your own agent platform to Port Software Factory with the Ocean 1.0.0 Factory Executor SDK.
---

# Ocean factory worker

An Ocean 1.0.0 integration that runs factory stages on your agent. Ocean registers the executors and publishes the factory executor to Port; you write the agent calls.

## 1. Connect your agent: `factory/worker.py`

```python
class ExampleWorker(SessionRunner):
    async def start(self, inputs: StartInputs, port_token: str | None) -> SessionRecord:
        # Open a session, or continue inputs.sessionId. Return in seconds.
        # inputs.apiToken is for your platform, port_token for the agent's Port MCP.
        ...

    async def run(self, inputs: StartInputs, session: SessionRecord) -> None:
        # Wait for the agent, then report the outcome.
        await report_work_item(
            inputs.task,
            session,
            Report(outcome="success", artifacts={"pr_url": pr_url}, usage=usage),
        )
```

- Only a report with an `outcome` ends the try: `success`, `failed`, `needs_info`, `changes_requested` or `error`.
- `inputs.task` is `None` when the action runs outside a factory, so there is nothing to report.
- The runner sends progress reports, stops `run()` once the try is closed, and reports `error` with `retry=True` if `run()` raises.
- `CheckpointFailed` means the try is still open: fix the artifacts and report again.

Also make `SessionRunner.abort` call your platform's terminate-session API.

## 2. Add a stage setting: `factory/inputs.py`

Add a field to `StageSettings`. It appears on the stage and arrives as `inputs.<name>`. Give it a default unless every stage must set it, and use `sensitive_field()` for secrets. `task`, `prompt` and `sessionId` are reserved names.

## 3. Add an action: `actions/`

1. Subclass `AbstractFactoryExecutor` with `ACTION_NAME`, `ACTION_DESCRIPTION` and an `ACTION_INPUTS` model that extends `AbstractActionInput`.
2. Add it to `action_executors` in `integration.py`. Do not register it in `main.py` or declare it in `.port/spec.json`.

`FactoryExecutor` is validated when `integration.py` is imported: `start` needs `prompt`, every setting and an optional `sessionId`; `cancel` needs `sessionId`. Add `resume=` only if resuming differs from starting.

## 4. Keep the catalog current

- Replace `factory/catalog.py` with your platform's list APIs. `main.py` yields them on resync.
- For live status, follow `factory/examples/webhook_live_status.py` or `factory/examples/polling_live_status.py`.
- Link pull requests through `catalog.add_pull_request`, not a `work_item` relation.
- `_agent`, `_agent_session` and `_pull_request` are system blueprints. Do not copy them into `.port/resources`.

## 5. Check

```bash
make test
make lint
poetry run ocean definitions export . -o dist/definitions
```

`factory_executor.json` and `actions.json` in the export are what Port receives. See `docs/README.md` for execution identity and MCP, and `README.md` to run and configure a stage.
