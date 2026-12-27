from port_ocean.context.ocean import ocean
from port_ocean.core.handlers.actions.action_input import AbstractActionInput
from port_ocean.core.models import IntegrationRun
from pydantic import Field

from actions.abstract_executor import AbstractFactoryExecutor
from factory.catalog import catalog, publish_session
from factory.worker import get_worker


class AbortInputs(AbstractActionInput):
    sessionId: str = Field(title="Session ID")


class AbortExecutor(AbstractFactoryExecutor):
    """The factory's cancel action, run after it cancels a try or takes it over."""

    ACTION_NAME = "abort"
    ACTION_DESCRIPTION = "Stop a factory agent session"
    ACTION_INPUTS = AbortInputs

    async def execute(self, run: IntegrationRun) -> None:
        session_id = AbortInputs.from_execution_properties(
            run.execution_properties
        ).sessionId

        was_running = await get_worker().abort(session_id)
        if session := catalog.sessions.get(session_id):
            await publish_session(session)
        await ocean.port_client.report_run_completed(
            run,
            True,
            (
                f"Stopped session {session_id}"
                if was_running
                else f"Session {session_id} was not running here; asked the platform to stop it"
            ),
            status_label="Session aborted",
        )
