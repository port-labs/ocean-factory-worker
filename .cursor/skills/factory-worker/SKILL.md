---
name: factory-worker
description: Connect an agent platform to this Port software factory worker template. Use when wiring factory/worker.py, adding stage settings or actions, or changing how results are reported to Port.
---

# Factory worker

A Port Ocean 1.0.0 integration that runs software factory stages on an agent platform. Ocean registers the actions and publishes the factory executor to Port; you write the platform calls. Read `README.md` first.

## 1. Connect the platform: `factory/worker.py`

```python
class ExampleWorker(SessionRunner):
    async def start(self, inputs: StartInputs, port_token: str | None) -> SessionRecord:
        # Open a session, or continue inputs.sessionId. Return within seconds.
        # inputs.apiToken is for your platform, port_token for the agent's Port MCP.
        ...

    async def run(self, inputs: StartInputs, session: SessionRecord) -> None:
        # Wait for the agent, record usage on the session, then report the outcome.
        catalog.add_pull_request(session, {"url": pull_request_url})
        if inputs.task:
            await report_work_item(
                inputs.task,
                Report(outcome="success", artifacts={"pr_url": pull_request_url}),
            )
```

Also implement `terminate()` (must succeed for a session that already stopped), `create_agent()` and, for resync status, `fetch_sessions()`. Remove the mock agent registered in `__init__`, or replace it with your agents, and update `DEFAULT_AGENT_ID` in `factory/catalog.py`.

Reporting rules:

- Only a report with an `outcome` ends the try: `success`, `failed`, `needs_info` or `changes_requested`. Port rejects other fields and values, including usage and cost.
- `inputs.task` is `None` when the action runs outside a factory, so there is nothing to report.
- The runner sends progress reports, terminates the session once the try is closed, and reports `failed` with `retry=True` if `run()` raises.
- `CheckpointFailed` means the try is still open: catch it in `run()`, fix the artifacts and report again. Uncaught, it ends the try as `failed` and Port can retry with its message as feedback.
- `abort()` must not report. The factory has already closed the try.

## 2. Add a stage setting: `factory/inputs.py`

Add a field to `StageSettings`. It appears on the stage and arrives as `inputs.<name>`. Give it a default unless every stage must set it. Use `sensitive_field()` for secrets, and mark the same field sensitive on `StartInputs` (they share fields via inheritance). On the factory line, operators put the **name of a Port organization secret** in `config`, not the raw value.

```python
from port_ocean.config.base import sensitive_field
from pydantic import BaseModel, Field

class StageSettings(BaseModel):
    model: str = Field("fast", title="Model")
    apiToken: str | None = sensitive_field(
        default=None,
        title="Agent API token",
        description="On a stage, the name of a Port organization secret.",
    )

class StartInputs(StageSettings, AbstractActionInput):
    prompt: str
    ...
```

See `examples/factory-line/README.md` (step 4) and `line.json` for `apiToken: "MY_AGENT_PLATFORM_TOKEN"`. `task`, `prompt` and `sessionId` are reserved names.

## 3. Add installation configuration: `.port/spec.json`

Add it under `configurations` and read it with `ocean.integration_config["snake_case_name"]`.

## 4. Add an action: `actions/`

1. Subclass `AbstractFactoryExecutor` with `ACTION_NAME`, `ACTION_DESCRIPTION` and an `ACTION_INPUTS` model that extends `AbstractActionInput`.
2. Add it to `action_executors` in `integration.py`. Do not register it in `main.py` or declare it in `.port/spec.json`.

`FactoryExecutor` is validated when `integration.py` is imported: `start` needs `prompt`, every setting and an optional `sessionId`; `cancel` needs `sessionId`. Add `resume=` only if resuming differs from starting.

## 5. Keep the catalog current

- `factory/catalog.py` is in memory. Back it with your platform's list APIs so a restart does not forget sessions.
- Update webhook parsing in `factory/webhook.py` to your platform's payload and signature.
- Link pull requests with `catalog.add_pull_request`, not a `work_item` relation.
- `_agent`, `_agent_session` and `_pull_request` are Port system blueprints. Do not add them to `.port/resources`; change the mapping in `port-app-config.yml` instead. Use `provider: external_agent` and identifiers `external_agent:<id>`; session `provider_status` must be `running`, `idle`, `ended`, `failed`, or `cancelled`.

## 6. Check

```bash
make test
make lint
make definitions
```

`build/definitions/factory_executor.json` and `actions.json` are what Port receives. Tests in `tests/` mock Port; update them with your platform calls mocked too.
