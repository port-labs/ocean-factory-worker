from loguru import logger
from port_ocean.context.ocean import ocean
from port_ocean.core.handlers.actions.action_input import AbstractActionInput
from port_ocean.core.models import IntegrationRun, WorkflowNodeRun
from pydantic import ConfigDict, Field

from actions.abstract_executor import AbstractFactoryExecutor
from factory.catalog import PROVIDER, catalog
from factory.client import report_work_item
from integration import ObjectKind

ABORTING_STATUS_LABEL = "Aborting session"
SESSION_ABORTED_STATUS_LABEL = "Session aborted"


class AbortInputs(AbstractActionInput):
    model_config = ConfigDict(extra="allow")

    sessionId: str = Field(min_length=1)


class AbortExecutor(AbstractFactoryExecutor):
    """Ocean analog of Devin ``terminate_session`` / Claude ``cancel_session``."""

    ACTION_NAME = "abort"

    async def _get_partition_key(self, run: IntegrationRun) -> str | None:
        return run.execution_properties.get("sessionId")

    async def execute(self, run: IntegrationRun) -> None:
        inputs = AbortInputs.from_execution_properties(run.execution_properties)
        session_id = inputs.sessionId.removeprefix(f"{PROVIDER}:")

        await ocean.port_client.post_run_log(
            run,
            f"Aborting factory session {session_id}",
            status_label=ABORTING_STATUS_LABEL,
            should_raise=False,
        )

        worker = self.worker()
        live = worker.live(session_id)
        aborted = await worker.abort(session_id)
        record = catalog.get_session(session_id)
        if record is not None:
            record.status = "cancelled"
            catalog.upsert_session(record)
            await self.register_entity(ObjectKind.SESSION, record.raw(), run)

        if live is not None:
            try:
                await report_work_item(
                    live.task,
                    outcome="error",
                    retry=False,
                    reason=f"Session {session_id} was aborted",
                    session=live.session,
                )
            except Exception as error:
                logger.warning(
                    f"Failed to report abort for session {session_id}: {error}"
                )

        if isinstance(run, WorkflowNodeRun):
            run.output["sessionId"] = session_id
            run.output["aborted"] = aborted

        logger.info(f"Aborted factory session {session_id} for run {run.id}")
        await ocean.port_client.report_run_completed(
            run,
            True,
            (
                f"Aborted factory session {session_id}"
                if aborted
                else f"No live factory session {session_id}"
            ),
            status_label=SESSION_ABORTED_STATUS_LABEL,
        )
