"""Live session status for platforms without webhooks.

To use it, yield ``await refresh_sessions_from_vendor()`` from the session resync
handler in ``main.py`` and set ``OCEAN__SCHEDULED_RESYNC_INTERVAL`` (minutes).
"""

from typing import Any

from factory.catalog import catalog


async def fetch_vendor_sessions() -> list[dict[str, Any]]:
    """Replace with your platform's list-sessions call.

    Rows look like ``{"id", "status", "usage", "pull_requests": [{"url"}]}``.
    """
    return []


async def refresh_sessions_from_vendor() -> list[dict[str, Any]]:
    for row in await fetch_vendor_sessions():
        catalog.apply_vendor_session(row)
    return catalog.list_sessions()
