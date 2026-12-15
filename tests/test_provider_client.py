from __future__ import annotations

import pytest

from factory.catalog import SessionRecord, catalog
from factory.provider_client import FACTORY_TRACE_METADATA_KEY, ProviderClient


@pytest.mark.asyncio
async def test_attach_session_trace_lists_in_metadata() -> None:
    catalog.reset()
    catalog.upsert_session(
        SessionRecord(
            id="sess_1",
            title="Run",
            url="http://localhost/sessions/sess_1",
            agent_id="example-worker",
            model="mock",
            prompt="p",
        )
    )
    client = ProviderClient()
    await client.attach_session_trace("sess_1", "str_abc123")
    rows = await client.list_sessions()
    assert rows[0]["metadata"][FACTORY_TRACE_METADATA_KEY] == "str_abc123"


@pytest.mark.asyncio
async def test_abort_sessions_matching_by_stage_run_metadata() -> None:
    catalog.reset()
    record = SessionRecord(
        id="sess_1",
        title="Run",
        url="http://localhost/sessions/sess_1",
        agent_id="example-worker",
        model="mock",
        prompt="p",
        factory_stage_run="str_abc123",
    )
    catalog.upsert_session(record)
    client = ProviderClient()
    assert await client.abort_sessions_matching("str_abc123") == 1
    assert catalog.get_session("sess_1") is not None
    assert catalog.get_session("sess_1").status == "cancelled"
