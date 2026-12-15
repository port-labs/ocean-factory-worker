from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

PROVIDER = "external_worker"
DEFAULT_AGENT_ID = "example-worker"


def catalog_identifier(raw_id: str) -> str:
    """Port `_agent` / `_agent_session` identifiers are ``<provider>:<platform id>``."""
    if raw_id.startswith(f"{PROVIDER}:"):
        return raw_id
    return f"{PROVIDER}:{raw_id}"


def _now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass
class AgentRecord:
    id: str
    name: str
    model: str
    prompt: str
    url: str
    provider: str = PROVIDER

    def raw(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "catalog_id": catalog_identifier(self.id),
            "name": self.name,
            "external_id": self.id,
            "model": self.model,
            "prompt": self.prompt,
            "instructions": self.prompt,
            "url": self.url,
            "provider": self.provider,
            "provider_status": "active",
        }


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
    created_at: str = field(default_factory=_now)
    provider: str = PROVIDER

    def raw(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "catalog_id": catalog_identifier(self.id),
            "title": self.title,
            "url": self.url,
            "agent_id": self.agent_id,
            "agent_catalog_id": catalog_identifier(self.agent_id),
            "external_id": self.id,
            "model": self.model,
            "prompt": self.prompt,
            "status": self.status,
            "provider_status": self.status,
            "provider": self.provider,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cost_usd": self.cost_usd,
            "usage": {
                "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens,
                "cost_usd": self.cost_usd,
            },
            "created_at": self.created_at,
            "started_at": self.created_at,
        }


class Catalog:
    """In-memory Agent / Agent Session store used by resync and actions.

    Swap this for your vendor's list APIs in ``main.py`` resync handlers.
    """

    def __init__(self) -> None:
        self.agents: dict[str, AgentRecord] = {}
        self.sessions: dict[str, SessionRecord] = {}
        self.reset()

    def reset(self) -> None:
        self.agents = {}
        self.sessions = {}
        self.ensure_agent(
            AgentRecord(
                id=DEFAULT_AGENT_ID,
                name="Example factory worker",
                model="mock",
                prompt="You are a cookie-cutter Port factory worker. Replace this prompt.",
                url="http://localhost:8000/agents/example-worker",
            )
        )

    def ensure_agent(self, agent: AgentRecord) -> AgentRecord:
        self.agents[agent.id] = agent
        return agent

    def upsert_session(self, session: SessionRecord) -> SessionRecord:
        self.sessions[session.id] = session
        return session

    def get_session(self, session_id: str) -> SessionRecord | None:
        return self.sessions.get(session_id)

    def list_agents(self) -> list[dict[str, Any]]:
        return [agent.raw() for agent in self.agents.values()]

    def list_sessions(self) -> list[dict[str, Any]]:
        return [session.raw() for session in self.sessions.values()]


catalog = Catalog()
