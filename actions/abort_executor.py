from dataclasses import asdict

from port_ocean.context.ocean import ocean
from port_ocean.core.handlers.actions.action_input import AbstractActionInput
from port_ocean.core.models import IntegrationRun
from pydantic import Field

from actions.abstract_executor import AbstractFactoryExecutor
from factory.catalog import catalog
from factory.worker import get_worker
from kinds import ObjectKind


class AbortInputs(AbstractActionInput):
    sessionId: str = Field(title="Session ID")


class AbortExecutor(AbstractFactoryExecutor):
    """The factory's cancel action."""

    ACTION_NAME = "abort"
    ACTION_DESCRIPTION = "Cancel a live factory agent session"
    ACTION_INPUTS = AbortInputs

    async def execute(self, run: IntegrationRun) -> None:
        session_id = AbortInputs.from_execution_properties(
            run.execution_properties
        ).sessionId

        aborted = await get_worker().abort(session_id)
        if session := catalog.sessions.get(session_id):
            await self.upsert_entity(ObjectKind.SESSION, asdict(session))
        await ocean.port_client.report_run_completed(
            run,
            True,
            (
                f"Aborted session {session_id}"
                if aborted
                else f"No live session {session_id}"
            ),
            status_label="Session aborted",
        )
