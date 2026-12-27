"""Inputs of the ``start`` action. Edit ``StageSettings`` to add your own stage settings."""

from port_ocean.config.base import sensitive_field
from port_ocean.core.handlers.actions.action_input import AbstractActionInput
from port_ocean.core.handlers.factory_executor.task import FactoryTaskEnvelope
from pydantic import BaseModel, Field

from factory.catalog import DEFAULT_AGENT_ID


class StageSettings(BaseModel):
    """What a user can set on a factory stage that runs on this integration."""

    agentId: str = Field(
        DEFAULT_AGENT_ID, title="Agent ID", description="Agent that runs the stage"
    )
    model: str = Field("fast", title="Model", description="Model the agent uses")
    apiToken: str | None = sensitive_field(
        default=None,
        title="Agent API token",
        description=(
            "Token for your agent platform. On a factory stage, the name of a Port "
            "organization secret."
        ),
    )


class StartInputs(StageSettings, AbstractActionInput):
    """The factory sends the prompt, each stage setting and the task as separate inputs."""

    prompt: str = Field(title="Prompt")
    sessionId: str | None = Field(
        None, title="Session ID", description="Session to continue"
    )
    task: FactoryTaskEnvelope | None = Field(None, title="Factory task")
