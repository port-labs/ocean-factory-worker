"""Polling-based live catalog + session status (vendors without webhooks).

Wire this pattern in ``main.py`` after you replace ``factory/catalog.py`` in-memory
storage with your agent platform's list APIs.

Ocean's default event listener is ``POLLING``: resync handlers run on a schedule,
and action handlers upsert entities immediately after ``start`` / ``create``.
"""

from __future__ import annotations

from typing import Any

from factory.catalog import AgentRecord, SessionRecord, catalog


async def fetch_agents_from_vendor() -> list[dict[str, Any]]:
    """Replace with GET /agents (or equivalent) from your platform."""
    return catalog.list_agents()


async def fetch_sessions_from_vendor() -> list[dict[str, Any]]:
    """Replace with GET /sessions filtered to open + recently ended."""
    return catalog.list_sessions()


async def fetch_pull_requests_from_vendor() -> list[dict[str, Any]]:
    """Pull requests discovered from vendor session payloads (see ``merge_session_status``)."""
    return catalog.list_pull_requests()


def merge_session_status(record: SessionRecord, vendor_row: dict[str, Any]) -> None:
    """Map vendor fields onto the catalog shape your port-app-config expects."""
    status = vendor_row.get("status") or vendor_row.get("provider_status")
    if isinstance(status, str):
        record.status = status
    usage = vendor_row.get("usage")
    if isinstance(usage, dict):
        record.input_tokens = int(usage.get("input_tokens") or record.input_tokens)
        record.output_tokens = int(usage.get("output_tokens") or record.output_tokens)
        record.cost_usd = float(usage.get("cost_usd") or record.cost_usd)
    metadata = vendor_row.get("metadata")
    if isinstance(metadata, dict):
        trace = metadata.get("port_factory_stage_run")
        if isinstance(trace, str):
            record.factory_stage_run = trace
    trace_field = vendor_row.get("factory_stage_run")
    if isinstance(trace_field, str):
        record.factory_stage_run = trace_field
    catalog.apply_vendor_session_pull_requests(record.id, vendor_row)
    catalog.upsert_session(record)


def merge_agent_status(record: AgentRecord, vendor_row: dict[str, Any]) -> None:
    model = vendor_row.get("model")
    if isinstance(model, str):
        record.model = model
    prompt = vendor_row.get("instructions") or vendor_row.get("prompt")
    if isinstance(prompt, str):
        record.prompt = prompt
    catalog.ensure_agent(record)


async def refresh_catalog_from_vendor() -> (
    tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]
):
    """Called from ``@ocean.on_resync`` handlers to push fresh rows into Port."""
    agents = await fetch_agents_from_vendor()
    sessions = await fetch_sessions_from_vendor()
    for vendor_row in sessions:
        session_id = vendor_row.get("id")
        if isinstance(session_id, str):
            record = catalog.get_session(session_id)
            if record is not None:
                merge_session_status(record, vendor_row)
    pull_requests = await fetch_pull_requests_from_vendor()
    return agents, sessions, pull_requests
