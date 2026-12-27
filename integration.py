from typing import Literal

from port_ocean.core.handlers.factory_executor.models import FactoryExecutor
from port_ocean.core.handlers.port_app_config.api import APIPortAppConfig
from port_ocean.core.handlers.port_app_config.models import (
    PortAppConfig,
    ResourceConfig,
    Selector,
)
from port_ocean.core.integrations.base import BaseIntegration
from pydantic.v1 import Field

from actions.abort_executor import AbortExecutor
from actions.create_executor import CreateExecutor
from actions.start_executor import StartExecutor
from factory.inputs import StageSettings


class AgentResourceConfig(ResourceConfig):
    kind: Literal["agent"] = Field(
        description="Factory worker agent resource kind",
        title="Agent",
    )
    selector: Selector = Field(
        title="Agent Selector",
        description="Selector for the agent resource.",
    )


class SessionResourceConfig(ResourceConfig):
    kind: Literal["session"] = Field(
        description="Factory worker session resource kind",
        title="Session",
    )
    selector: Selector = Field(
        title="Session Selector",
        description="Selector for the session resource.",
    )


class PullRequestResourceConfig(ResourceConfig):
    kind: Literal["pull_request"] = Field(
        description="Pull requests opened by agent sessions",
        title="Pull request",
    )
    selector: Selector = Field(
        title="Pull request selector",
        description="Selector for pull request resources.",
    )


class FactoryWorkerPortAppConfig(PortAppConfig):
    resources: list[
        AgentResourceConfig | SessionResourceConfig | PullRequestResourceConfig
    ] = Field(
        description="Resources for the Ocean factory worker",
        title="Resources",
        default_factory=list,
    )  # type: ignore[assignment]


class FactoryWorkerIntegration(BaseIntegration):
    class AppConfigHandlerClass(APIPortAppConfig):
        CONFIG_CLASS = FactoryWorkerPortAppConfig

    action_executors = [CreateExecutor, StartExecutor, AbortExecutor]
    factory_executor = FactoryExecutor(
        title="Ocean factory worker",
        start=StartExecutor,
        cancel=AbortExecutor,
        settings=StageSettings,
        instructions="If you opened a pull request, report its URL as artifacts.pr_url.",
    )
