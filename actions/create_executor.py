from dataclasses import asdict
from typing import Any

from port_ocean.config.base import SchemaFormat, formatted_field
from port_ocean.context.ocean import ocean
from port_ocean.core.handlers.actions.action_input import AbstractActionInput
from port_ocean.core.models import IntegrationRun, WorkflowNodeRun
from pydantic import Field

from actions.abstract_executor import AbstractFactoryExecutor
from factory.catalog import AgentRecord, catalog, upsert_entity
from factory.golden_path import run_agent_golden_path
from factory.worker import get_worker
from kinds import ObjectKind


class CreateInputs(AbstractActionInput):
    name: str = Field(min_length=1, title="Name")
    model: str = Field(min_length=1, title="Model")
    instructions: str | None = Field(None, title="Instructions")
    config: dict[str, Any] = formatted_field(
        SchemaFormat.JQ_OBJECT,
        default_factory=dict,
        title="Additional configuration",
        description="Extra inputs for the golden path action, when one is configured",
    )


class CreateExecutor(AbstractFactoryExecutor):
    """Create an agent that a stage can select with its ``agentId`` setting."""

    ACTION_NAME = "create"
    ACTION_DESCRIPTION = "Create an agent that factory stages can run on"
    ACTION_INPUTS = CreateInputs

    async def execute(self, run: IntegrationRun) -> None:
        inputs = CreateInputs.from_execution_properties(run.execution_properties)
        instructions = inputs.instructions or inputs.name
        worker = get_worker()
        if golden_path := ocean.integration_config["agent_golden_path_identifier"]:
            agent_id = await run_agent_golden_path(
                golden_path,
                {
                    **inputs.model_dump(exclude={"config"}, exclude_none=True),
                    **inputs.config,
                },
            )
        else:
            agent_id = await worker.create_agent(
                inputs.name, inputs.model, instructions
            )

        agent = AgentRecord(
            id=agent_id,
            name=inputs.name,
            model=inputs.model,
            instructions=instructions,
            url=f"{worker.session_base_url}/agents/{agent_id}",
        )
        catalog.agents[agent_id] = agent
        await upsert_entity(ObjectKind.AGENT, asdict(agent))

        if isinstance(run, WorkflowNodeRun):
            run.output.update(agentId=agent.id, url=agent.url)
        await ocean.port_client.report_run_completed(
            run, True, f"Created agent {agent.id}", status_label="Agent created"
        )
