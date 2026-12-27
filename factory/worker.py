"""Your agent platform. This is the file to edit when you fork this template.

``ExampleWorker`` is a mock that needs no LLM. Replace each method with calls to your platform.
"""

import asyncio
import uuid
from functools import cache
from typing import Any

from loguru import logger
from port_ocean.context.ocean import ocean

from factory.catalog import DEFAULT_AGENT_ID, AgentRecord, SessionRecord, catalog
from factory.client import Report, report_work_item
from factory.inputs import StartInputs
from factory.session_runner import SessionRunner

MOCK_PULL_REQUEST_URL = "https://github.com/example/repo/pull/1"


class ExampleWorker(SessionRunner):
    def __init__(self, session_base_url: str, mock_step_seconds: float = 0.5) -> None:
        super().__init__()
        self.session_base_url = session_base_url
        self.mock_step_seconds = mock_step_seconds
        catalog.agents[DEFAULT_AGENT_ID] = AgentRecord(
            id=DEFAULT_AGENT_ID,
            name="Example factory worker",
            model="mock",
            instructions="You are a Port factory worker. Replace these instructions.",
            url=f"{session_base_url}/agents/{DEFAULT_AGENT_ID}",
        )

    async def create_agent(self, name: str, model: str, instructions: str) -> str:
        """Create an agent on your platform and return its ID.

        Not called when ``agentGoldenPathIdentifier`` is set.
        """
        return f"agent_{uuid.uuid4().hex[:12]}"

    async def start(self, inputs: StartInputs, port_token: str | None) -> SessionRecord:
        """Open a session, or continue ``inputs.sessionId``, and return right away.

        ``inputs.apiToken`` is your platform's token. ``port_token`` is the stage's
        execution identity, for the agent's Port MCP connection.
        """
        session = catalog.sessions.get(inputs.sessionId) if inputs.sessionId else None
        if session is None:
            if inputs.sessionId:
                logger.warning(f"Unknown session {inputs.sessionId}; starting a new one")
            session_id = f"sess_{uuid.uuid4().hex[:12]}"
            session = SessionRecord(
                id=session_id,
                title=(
                    inputs.task.work_item.title if inputs.task else inputs.prompt[:80]
                ),
                url=f"{self.session_base_url}/sessions/{session_id}",
                agent_id=inputs.agentId,
                model=inputs.model,
                prompt=inputs.prompt,
            )
            catalog.sessions[session_id] = session
        session.prompt = inputs.prompt
        session.status = "running"
        return session

    async def run(self, inputs: StartInputs, session: SessionRecord) -> None:
        """Do the work, then report its outcome.

        Every try must end with a report that has an ``outcome``. Progress reports are
        sent for you, and an exception is reported as a failure that can be retried.
        """
        await asyncio.sleep(self.mock_step_seconds)
        session.input_tokens, session.output_tokens = 12, 4
        catalog.add_pull_request(session, {"url": MOCK_PULL_REQUEST_URL})
        if inputs.task:
            await report_work_item(
                inputs.task,
                Report(
                    outcome="success", artifacts={"pr_url": MOCK_PULL_REQUEST_URL}
                ),
            )
        session.status = "ended"

    async def terminate(self, session_id: str) -> None:
        """Stop the session on your platform. It must succeed if it already stopped.

        The mock runs inside this process, so cancelling ``run()`` is enough.
        """

    async def fetch_sessions(self) -> list[dict[str, Any]]:
        """Return your platform's sessions, so every resync picks up their status.

        Each row looks like ``{"id", "status", "usage": {"input_tokens",
        "output_tokens", "cost_usd"}, "pull_requests": [{"url"}]}``.
        """
        return []


@cache
def get_worker() -> ExampleWorker:
    """One per process, so abort sees the sessions that start opened."""
    return ExampleWorker(ocean.integration_config["session_base_url"].rstrip("/"))
