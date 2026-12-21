"""Webhook-based live catalog + session status (when the vendor supports callbacks).

Register ``ExampleSessionWebhookProcessor`` on your worker actions via
``WEBHOOK_PROCESSOR_CLASS`` (see Claude managed-agents / Cursor Cloud Agents).
Point the vendor at ``{OCEAN__BASE_URL}/integrations/webhook``.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

from port_ocean.context.event import EventType, event_context
from port_ocean.context.ocean import ocean
from port_ocean.core.handlers.port_app_config.models import ResourceConfig
from port_ocean.core.handlers.webhook.abstract_webhook_processor import (
    AbstractWebhookProcessor,
)
from port_ocean.core.handlers.webhook.webhook_event import WebhookEventRawResults

from factory.catalog import catalog
from integration import ObjectKind


def _webhook_signature_hex(secret: str, payload: dict[str, Any]) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class ExampleSessionWebhookProcessor(AbstractWebhookProcessor):
    """Map one vendor webhook payload to catalog upserts."""

    async def authenticate(
        self, payload: dict[str, Any], headers: dict[str, str]
    ) -> bool:
        secret = ocean.integration_config.get("webhook_signing_secret")
        authenticated = False
        if secret:
            signature = headers.get("x-signature") or headers.get("X-Signature")
            if isinstance(signature, str) and isinstance(secret, str):
                expected = _webhook_signature_hex(secret, payload)
                provided = (
                    signature.removeprefix("sha256=")
                    if signature.startswith("sha256=")
                    else signature
                )
                authenticated = hmac.compare_digest(expected, provided)
        return authenticated

    async def handle_event(
        self, payload: dict[str, Any], resource: ResourceConfig
    ) -> WebhookEventRawResults:
        kind = payload.get("kind")
        raw = payload.get("data")
        updated: list[dict[str, Any]] = []
        if isinstance(raw, dict):
            if kind == ObjectKind.SESSION:
                session_id = raw.get("id")
                if isinstance(session_id, str):
                    record = catalog.get_session(session_id)
                    if record is not None:
                        status = raw.get("status")
                        if isinstance(status, str):
                            record.status = status
                        catalog.apply_vendor_session_pull_requests(session_id, raw)
                        catalog.upsert_session(record)
            elif kind == ObjectKind.AGENT:
                agent_id = raw.get("id")
                if isinstance(agent_id, str) and agent_id in catalog.agents:
                    agent = catalog.agents[agent_id]
                    name = raw.get("name")
                    if isinstance(name, str):
                        agent.name = name
                    catalog.ensure_agent(agent)
            updated = [raw]

        await ocean.integration.port_app_config_handler.get_port_app_config(
            use_cache=False
        )
        async with event_context(EventType.HTTP_REQUEST, trigger_type="machine"):
            if isinstance(kind, str) and updated:
                await ocean.register_raw(kind, updated)
                if kind == ObjectKind.SESSION and isinstance(raw, dict):
                    session_id = raw.get("id")
                    session_record = (
                        catalog.get_session(session_id)
                        if isinstance(session_id, str)
                        else None
                    )
                    if session_record is not None:
                        pr_urls = set(session_record.pull_request_urls)
                        pr_rows = [
                            row
                            for row in catalog.list_pull_requests()
                            if row.get("url") in pr_urls
                        ]
                        if pr_rows:
                            await ocean.register_raw(ObjectKind.PULL_REQUEST, pr_rows)

        return WebhookEventRawResults(
            updated_raw_results=updated,
            deleted_raw_results=[],
        )
