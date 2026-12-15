from __future__ import annotations

from unittest.mock import patch

import pytest

from factory.golden_path import provision_agent, provision_agent_mock


@pytest.mark.asyncio
async def test_provision_agent_without_golden_path_generates_id() -> None:
    with patch("factory.golden_path.ocean") as ocean:
        ocean.integration_config = {}
        record = await provision_agent(
            name="A",
            model="fast",
            instructions="hi",
            config={},
            session_base_url="http://localhost:8000",
        )
    assert record.id.startswith("agent_")
    assert record.url.endswith(record.id)


@pytest.mark.asyncio
async def test_provision_agent_mock_fixed_id() -> None:
    record = await provision_agent_mock(
        name="A",
        model="fast",
        instructions=None,
        session_base_url="http://localhost:8000",
        agent_id="agent_fixed",
    )
    assert record.id == "agent_fixed"
