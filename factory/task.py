from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

FACTORY_TASK_VERSION = "factory.task/v1"


class FactoryTaskParseError(ValueError):
    """Raised when execution properties are not a valid factory.task/v1 envelope."""


class Attempt(BaseModel):
    model_config = ConfigDict(extra="ignore")

    number: int = 1
    max: int = 1
    deadline: str | None = None


class WorkItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    identifier: str
    title: str | None = None
    description: str | None = None
    source_url: str | None = None
    requested_by: str | None = None


class Stage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    identifier: str = "unknown"
    title: str | None = None
    instructions: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)


class SessionContinue(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    continue_id: str | None = Field(default=None, alias="continue")


class ReportSpec(BaseModel):
    model_config = ConfigDict(extra="ignore")

    url: str
    token: str
    heartbeat_seconds: int = 300


class Task(BaseModel):
    """Customer-facing factory.task/v1 envelope."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    version: str
    stage_run: str
    work_item: WorkItem
    reporting: ReportSpec = Field(alias="report")
    attempt: Attempt = Field(default_factory=Attempt)
    line: str | None = None
    stage: Stage = Field(default_factory=Stage)
    inputs: dict[str, Any] = Field(default_factory=dict)
    expected_output: dict[str, Any] = Field(default_factory=dict)
    feedback: dict[str, Any] = Field(default_factory=dict)
    session: SessionContinue | None = None
    prompt: str | None = None

    async def report(self, **body: Any) -> Any:
        # Circular: client.report_work_item types Task; this method calls the client.
        from factory.client import report_work_item

        return await report_work_item(self, **body)

    @property
    def continue_session_id(self) -> str | None:
        if self.session is None:
            return None
        return self.session.continue_id


class Session(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    url: str


def _envelope_from_execution_properties(
    execution_properties: dict[str, Any],
) -> dict[str, Any]:
    nested = execution_properties.get("task")
    if isinstance(nested, dict):
        return nested
    return execution_properties


def parse_factory_task(execution_properties: dict[str, Any]) -> Task:
    """Parse a factory.task/v1 envelope from an Ocean action payload.

    Accepts either ``{"task": {<envelope>}}`` (spec.json input) or the envelope
    itself as the execution properties (Port factory outlet).
    """
    envelope = _envelope_from_execution_properties(execution_properties)
    try:
        task = Task.model_validate(envelope)
    except ValidationError as error:
        raise FactoryTaskParseError(
            f"Invalid factory.task/v1 envelope: {error}"
        ) from error
    if task.version != FACTORY_TASK_VERSION:
        raise FactoryTaskParseError(
            f"Unsupported factory task version {task.version!r}; "
            f"this worker implements {FACTORY_TASK_VERSION}"
        )
    return task
