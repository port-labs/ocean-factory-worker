from __future__ import annotations

import uuid

from factory.catalog import catalog
from factory.executor import FactoryExecutor
from factory.task import Session, Task

# ---------------------------------------------------------------------------
# Customer file: implement start() (and optionally run()) for your agent.
# Keep Ocean action executors and factory.report() as they are.
# ---------------------------------------------------------------------------


class ExampleWorker(FactoryExecutor):
    """Cookie-cutter worker. ``start`` returns a Session; ``run`` is the agent loop.

    ``run`` defaults to a deterministic mock (no paid LLM). Replace ``run`` with
    your model / CI / script. Finish only via ``await task.report(outcome=...)``.
    """

    async def start(self, task: Task) -> Session:
        stage_config = task.stage.config
        model_value = stage_config.get("model")
        model = str(model_value) if model_value else "mock"
        continue_id = task.continue_session_id
        if continue_id:
            existing = catalog.get_session(continue_id)
            if existing is not None:
                existing.status = "running"
                existing.prompt = task.prompt or existing.prompt
                catalog.upsert_session(existing)
                return Session(id=existing.id, url=existing.url)

        session_id = f"sess_{uuid.uuid4().hex[:12]}"
        title = task.work_item.title or task.work_item.identifier
        record = self.remember_session(
            session_id=session_id,
            title=title,
            model=model,
            prompt=task.prompt or task.stage.instructions or title,
        )
        return Session(id=record.id, url=record.url)


def example_worker_from_integration_config() -> ExampleWorker:
    from port_ocean.context.ocean import ocean

    config = ocean.integration_config
    return ExampleWorker(
        session_base_url=str(
            config.get("session_base_url") or "http://localhost:8000"
        ),
        mock_step_seconds=float(config.get("mock_step_seconds") or 0.5),
    )