"""Your agent goes here: implement start() and run()."""

import asyncio
import uuid
from functools import cache

from port_ocean.context.ocean import ocean

from factory.catalog import SessionRecord, catalog
from factory.client import Report, report_work_item
from factory.inputs import StartInputs
from factory.session_runner import SessionRunner

MOCK_PULL_REQUEST_URL = "https://github.com/example/repo/pull/1"


class ExampleWorker(SessionRunner):
    def __init__(self, session_base_url: str, mock_step_seconds: float = 0.5) -> None:
        super().__init__()
        self.session_base_url = session_base_url
        self.mock_step_seconds = mock_step_seconds

    async def start(self, inputs: StartInputs, port_token: str | None) -> SessionRecord:
        """Open a session, or continue ``inputs.sessionId``. Return in seconds.

        Call your platform here with ``inputs.apiToken``, and give ``port_token``
        (the stage's execution identity) to the agent as its Port MCP token.
        """
        session = catalog.sessions.get(inputs.sessionId) if inputs.sessionId else None
        if session is None:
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
        """The agent loop, mocked so it needs no LLM. A try ends only by reporting."""
        await asyncio.sleep(self.mock_step_seconds)
        session.input_tokens, session.output_tokens = 12, 4
        catalog.add_pull_request(session, {"url": MOCK_PULL_REQUEST_URL})
        if inputs.task:
            await report_work_item(
                inputs.task,
                session,
                Report(
                    outcome="success",
                    artifacts={"pr_url": MOCK_PULL_REQUEST_URL},
                    usage={
                        "input_tokens": session.input_tokens,
                        "output_tokens": session.output_tokens,
                        "cost_usd": session.cost_usd,
                    },
                ),
            )
        session.status = "ended"


@cache
def get_worker() -> ExampleWorker:
    """One per process, so abort sees the sessions that start opened."""
    return ExampleWorker(ocean.integration_config["session_base_url"])
