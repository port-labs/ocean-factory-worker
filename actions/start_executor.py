from dataclasses import asdict

from port_ocean.context.ocean import ocean
from port_ocean.core.handlers.actions.utils import get_run_access_token
from port_ocean.core.models import IntegrationRun

from actions.abstract_executor import AbstractFactoryExecutor
from factory.catalog import catalog
from factory.inputs import StartInputs
from factory.worker import get_worker
from kinds import ObjectKind


class StartExecutor(AbstractFactoryExecutor):
    """Open or continue a session and return at once. The outcome is reported later."""

    ACTION_NAME = "start"
    ACTION_DESCRIPTION = "Start or continue a factory agent session"
    ACTION_INPUTS = StartInputs

    async def _get_partition_key(self, run: IntegrationRun) -> str | None:
        return run.execution_properties.get("sessionId")

    async def execute(self, run: IntegrationRun) -> None:
        inputs = StartInputs.from_execution_properties(run.execution_properties)
        session = await get_worker().dispatch(inputs, get_run_access_token(run))

        # The factory reads sessionId to link the stage run to its _agent_session.
        await ocean.port_client.update_run_started(
            run,
            session.url,
            session.id,
            extra_output={"sessionId": session.id, "url": session.url},
            status_label="Session running",
        )
        if agent := catalog.agents.get(session.agent_id):
            await self.upsert_entity(ObjectKind.AGENT, asdict(agent))
        await self.upsert_entity(ObjectKind.SESSION, asdict(session))
        await ocean.port_client.report_run_completed(
            run,
            True,
            f"Dispatched session {session.id}: {session.url}",
            status_label="Session dispatched",
        )
