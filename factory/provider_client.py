from __future__ import annotations

from typing import Any

from factory.catalog import catalog

# Cookie-cutter mock: vendor session ``metadata`` (map of strings), like many agent
# platforms expose on list/get session APIs. Swap ``ProviderClient`` for your SDK.
FACTORY_TRACE_METADATA_KEY = "port_factory_stage_run"


class ProviderClient:
    """Minimal stand-in for your agent platform's session API."""

    async def attach_session_trace(self, session_id: str, stage_run: str) -> None:
        record = catalog.get_session(session_id)
        if record is None:
            return
        record.factory_stage_run = stage_run
        catalog.upsert_session(record)

    async def list_sessions(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for record in catalog.sessions.values():
            row = record.raw()
            metadata: dict[str, str] = {}
            if record.factory_stage_run:
                metadata[FACTORY_TRACE_METADATA_KEY] = record.factory_stage_run
            row["metadata"] = metadata
            rows.append(row)
        return rows

    async def terminate_session(self, session_id: str) -> bool:
        record = catalog.get_session(session_id)
        if record is None:
            return False
        if record.status in ("ended", "cancelled"):
            return False
        record.status = "cancelled"
        catalog.upsert_session(record)
        return True

    async def abort_sessions_matching(self, target: str) -> int:
        count = 0
        for row in await self.list_sessions():
            session_id = row.get("id")
            if not isinstance(session_id, str):
                continue
            metadata = row.get("metadata")
            trace = (
                metadata.get(FACTORY_TRACE_METADATA_KEY)
                if isinstance(metadata, dict)
                else None
            )
            if session_id != target and trace != target:
                continue
            if await self.terminate_session(session_id):
                count += 1
        return count
