"""In-memory agents, sessions and pull requests. Swap for your platform's APIs."""

import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

DEFAULT_AGENT_ID = "example-worker"
GITHUB_PULL_REQUEST_URL = re.compile(
    r"^https://github\.com/(?P<repository>[^/]+/[^/]+)/pull/(?P<number>\d+)"
)


@dataclass
class AgentRecord:
    id: str
    name: str
    model: str
    instructions: str
    url: str


@dataclass
class SessionRecord:
    id: str
    title: str
    url: str
    agent_id: str
    model: str
    prompt: str
    status: str = "running"
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    started_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    pull_request_urls: list[str] = field(default_factory=list)


class Catalog:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.agents = {
            DEFAULT_AGENT_ID: AgentRecord(
                id=DEFAULT_AGENT_ID,
                name="Example factory worker",
                model="mock",
                instructions="You are a Port factory worker. Replace these instructions.",
                url="http://localhost:8000/agents/example-worker",
            )
        }
        self.sessions: dict[str, SessionRecord] = {}
        self.pull_requests: dict[str, dict[str, Any]] = {}

    def add_pull_request(
        self, session: SessionRecord, pull_request: dict[str, Any]
    ) -> None:
        """Track a pull request a session opened.

        Needs ``url``. ``title``, ``provider_status``, ``source_branch``,
        ``target_branch`` and ``created_at`` are optional.
        """
        url = pull_request["url"]
        match = GITHUB_PULL_REQUEST_URL.match(url)
        if match is None:
            return
        repository, number = match["repository"], int(match["number"])
        catalog_id = f"github:{repository}#{number}"
        known = self.pull_requests.get(
            catalog_id, {"title": f"PR #{number}", "provider_status": "open"}
        )
        self.pull_requests[catalog_id] = {
            **known,
            **pull_request,
            "catalog_id": catalog_id,
            "provider": "github",
            "repository": repository,
            "number": number,
        }
        if url not in session.pull_request_urls:
            session.pull_request_urls.append(url)

    def apply_vendor_session(self, row: dict[str, Any]) -> SessionRecord | None:
        """Copy live status from your platform's session payload onto the record."""
        session = self.sessions.get(row["id"])
        if session is None:
            return None
        usage = row.get("usage", {})
        session.status = row.get("status", session.status)
        session.input_tokens = usage.get("input_tokens", session.input_tokens)
        session.output_tokens = usage.get("output_tokens", session.output_tokens)
        session.cost_usd = usage.get("cost_usd", session.cost_usd)
        for pull_request in row.get("pull_requests", []):
            self.add_pull_request(session, pull_request)
        return session

    def list_agents(self) -> list[dict[str, Any]]:
        return [asdict(agent) for agent in self.agents.values()]

    def list_sessions(self) -> list[dict[str, Any]]:
        return [asdict(session) for session in self.sessions.values()]

    def list_pull_requests(self) -> list[dict[str, Any]]:
        return list(self.pull_requests.values())


catalog = Catalog()
