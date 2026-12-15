from typing import Any

from loguru import logger
from port_ocean.context.ocean import ocean
from port_ocean.core.handlers.actions.action_input import AbstractActionInput
from port_ocean.core.models import IntegrationRun, WorkflowNodeRun
from port_ocean.exceptions.execution_manager import ActionExecutionError
from pydantic import ConfigDict, Field

from actions.abstract_executor import AbstractFactoryExecutor
from factory.catalog import catalog
from factory.golden_path import provision_agent
from integration import ObjectKind

CREATING_STATUS_LABEL = "Creating agent"
CREATE_FAILED_STATUS_LABEL = "Creation failed"
AGENT_CREATED_STATUS_LABEL = "Agent created"


class CreateInputs(AbstractActionInput):
    model_config = ConfigDict(strict=True)

    name: str = Field(min_length=1)
    model: str = Field(min_length=1)
    instructions: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)


class CreateExecutor(AbstractFactoryExecutor):
    """Create a factory agent (Claude ``create_agent`` / Cursor ``create_agent`` shape).

    Provisions through the install's Port golden-path self-service action when
    ``agentGoldenPathIdentifier`` is configured; otherwise uses a local mock id.
    """

    ACTION_NAME = "create"

    async def execute(self, run: IntegrationRun) -> None:
        inputs = CreateInputs.from_execution_properties(run.execution_properties)
        worker = self.worker()

        await ocean.port_client.post_run_log(
            run,
            f"Creating factory agent '{inputs.name}' with model {inputs.model}",
            status_label=CREATING_STATUS_LABEL,
            should_raise=False,
        )

        try:
            record = await provision_agent(
                name=inputs.name,
                model=inputs.model,
                instructions=inputs.instructions,
                config=inputs.config,
                session_base_url=worker.session_base_url,
            )
        except Exception as error:
            raise ActionExecutionError(
                f"Failed to create agent: {error}",
                status_label=CREATE_FAILED_STATUS_LABEL,
            ) from error

        catalog.ensure_agent(record)
        logger.info(f"Created factory agent {record.id} for run {run.id}")

        await self.register_entity(ObjectKind.AGENT, record.raw(), run)

        if isinstance(run, WorkflowNodeRun):
            run.output["agentId"] = record.id
            run.output["url"] = record.url

        await ocean.port_client.report_run_completed(
            run,
            True,
            f"Created agent {record.id}",
            status_label=AGENT_CREATED_STATUS_LABEL,
        )
