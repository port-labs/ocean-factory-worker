from typing import Any

from loguru import logger
from port_ocean.context.ocean import ocean
from port_ocean.core.handlers.actions.action_input import AbstractActionInput
from port_ocean.core.models import IntegrationRun, WorkflowNodeRun
from port_ocean.exceptions.execution_manager import ActionExecutionError
from pydantic import ConfigDict, Field

from actions.abstract_executor import AbstractFactoryExecutor
from factory.catalog import catalog
from factory.task import FactoryTaskParseError, parse_factory_task
from integration import ObjectKind

CREATING_STATUS_LABEL = "Creating session"
SESSION_RUNNING_STATUS_LABEL = "Session running"
SESSION_DISPATCHED_STATUS_LABEL = "Session dispatched"


class StartInputs(AbstractActionInput):
    """Optional wrapper. Factory may also pass the envelope at the root."""

    model_config = ConfigDict(extra="allow")

    task: dict[str, Any] | None = Field(default=None)


class StartExecutor(AbstractFactoryExecutor):
    """Ocean analog of Devin ``create_session`` / Claude ``trigger_agent``.

    Opens or continues a session, returns ``{dispatched, session}`` immediately,
    and finishes the factory try only via ``POST .../report``.
    """

    ACTION_NAME = "start"

    async def _get_partition_key(self, run: IntegrationRun) -> str | None:
        envelope = _envelope(run.execution_properties)
        session = envelope.get("session")
        if isinstance(session, dict):
            continue_id = session.get("continue")
            if isinstance(continue_id, str) and continue_id:
                return continue_id
        return None

    async def execute(self, run: IntegrationRun) -> None:
        try:
            task = parse_factory_task(run.execution_properties)
        except FactoryTaskParseError as error:
            raise ActionExecutionError(str(error)) from error

        await ocean.port_client.post_run_log(
            run,
            f"Starting factory session for {task.work_item.identifier}",
            status_label=CREATING_STATUS_LABEL,
            should_raise=False,
        )

        worker = self.worker()
        session = await worker.dispatch(task)
        logger.info(
            f"Dispatched factory session {session.id} for run {run.id}",
            session_id=session.id,
        )

        extra_output = {
            "dispatched": True,
            "session": session.model_dump(),
        }
        await ocean.port_client.update_run_started(
            run,
            session.url,
            session.id,
            extra_output=extra_output,
            status_label=SESSION_RUNNING_STATUS_LABEL,
        )

        agent = catalog.agents.get(worker.agent_id)
        if agent is not None:
            await self.register_entity(ObjectKind.AGENT, agent.raw(), run)
        record = catalog.get_session(session.id)
        if record is not None:
            await self.register_entity(ObjectKind.SESSION, record.raw(), run)

        if isinstance(run, WorkflowNodeRun):
            run.output["dispatched"] = True
            run.output["session"] = extra_output["session"]

        await ocean.port_client.report_run_completed(
            run,
            True,
            f"Dispatched factory session {session.id}: {session.url}",
            status_label=SESSION_DISPATCHED_STATUS_LABEL,
        )


def _envelope(execution_properties: dict[str, Any]) -> dict[str, Any]:
    nested = execution_properties.get("task")
    if isinstance(nested, dict):
        return nested
    return execution_properties
