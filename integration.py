from enum import StrEnum
from typing import Literal

from pydantic.v1 import Field
from port_ocean.core.handlers.port_app_config.api import APIPortAppConfig
from port_ocean.core.handlers.port_app_config.models import (
    PortAppConfig,
    ResourceConfig,
    Selector,
)
from port_ocean.core.integrations.base import BaseIntegration


class ObjectKind(StrEnum):
    AGENT = "agent"
    SESSION = "session"
    PULL_REQUEST = "pull_request"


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
