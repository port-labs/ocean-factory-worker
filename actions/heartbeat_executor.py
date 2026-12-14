from loguru import logger
from port_ocean.context.ocean import ocean
from port_ocean.core.handlers.actions.action_input import AbstractActionInput
from port_ocean.core.models import IntegrationRun, WorkflowNodeRun
from pydantic import ConfigDict, Field

from actions.abstract_executor import AbstractFactoryExecutor
from factory.catalog import catalog
from integration import ObjectKind

HEARTBEAT_STATUS_LABEL = "Heartbeat"
HEARTBEAT_SENT_STATUS_LABEL = "Heartbeat sent"


class HeartbeatInputs(AbstractActionInput):
    model_config = ConfigDict(extra="allow")

    sessionId: str = Field(min_length=1)
    progress: str | None = None


class HeartbeatExecutor(AbstractFactoryExecutor):
    """Progress report that doubles as liveness. ``open: false`` stops the loop."""

    ACTION_NAME = "heartbeat"

    async def _get_partition_key(self, run: IntegrationRun) -> str | None:
        return run.execution_properties.get("sessionId")

    async def execute(self, run: IntegrationRun) -> None:
        inputs = HeartbeatInputs.from_execution_properties(run.execution_properties)
        session_id = inputs.sessionId

        await ocean.port_client.post_run_log(
            run,
            f"Heartbeat for factory session {session_id}",
            status_label=HEARTBEAT_STATUS_LABEL,
            should_raise=False,
        )

        worker = self.worker()
        response = await worker.heartbeat(session_id, progress=inputs.progress)
        record = catalog.get_session(session_id)
        if record is not None:
            if response is not None and not response.open:
                record.status = "ended"
                catalog.upsert_session(record)
            await self.register_entity(ObjectKind.SESSION, record.raw(), run)

        open_flag = None if response is None else response.open
        if isinstance(run, WorkflowNodeRun):
            run.output["sessionId"] = session_id
            run.output["open"] = open_flag
            run.output["found"] = response is not None

        logger.info(
            f"Heartbeat for factory session {session_id} "
            f"(open={open_flag}) for run {run.id}"
        )
        await ocean.port_client.report_run_completed(
            run,
            True,
            (
                f"Heartbeat sent for session {session_id} (open={open_flag})"
                if response is not None
                else f"No live factory session {session_id}"
            ),
            status_label=HEARTBEAT_SENT_STATUS_LABEL,
        )
