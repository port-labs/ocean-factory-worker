"""Live session status for platforms that send webhooks.

To use it, set ``WEBHOOK_PROCESSOR_CLASS = SessionWebhookProcessor`` and
``WEBHOOK_PATH = "/webhook"`` on ``StartExecutor``, set ``OCEAN__BASE_URL``, and
point your platform at ``{OCEAN__BASE_URL}/integration/webhook`` with a payload
like ``{"session": {"id", "status", "usage", "pull_requests": [{"url"}]}}``.
"""

import hashlib
import hmac
import json
from dataclasses import asdict

from port_ocean.context.ocean import ocean
from port_ocean.core.handlers.port_app_config.models import ResourceConfig
from port_ocean.core.handlers.webhook.abstract_webhook_processor import (
    AbstractWebhookProcessor,
)
from port_ocean.core.handlers.webhook.webhook_event import (
    EventHeaders,
    EventPayload,
    WebhookEvent,
    WebhookEventRawResults,
)

from factory.catalog import catalog
from kinds import ObjectKind


class SessionWebhookProcessor(AbstractWebhookProcessor):
    async def should_process_event(self, event: WebhookEvent) -> bool:
        return "session" in event.payload

    async def get_matching_kinds(self, event: WebhookEvent) -> list[str]:
        return [ObjectKind.SESSION, ObjectKind.PULL_REQUEST]

    async def authenticate(self, payload: EventPayload, headers: EventHeaders) -> bool:
        secret = ocean.integration_config["webhook_signing_secret"]
        if not secret:
            return False
        # Assumes the platform signs canonical JSON. Many sign the raw body instead.
        body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        signature = headers.get("x-signature", "").removeprefix("sha256=")
        return hmac.compare_digest(expected, signature)

    async def validate_payload(self, payload: EventPayload) -> bool:
        session = payload.get("session")
        return isinstance(session, dict) and "id" in session

    async def handle_event(
        self, payload: EventPayload, resource: ResourceConfig
    ) -> WebhookEventRawResults:
        session = catalog.apply_vendor_session(payload["session"])
        rows = []
        if session and resource.kind == ObjectKind.SESSION:
            rows = [asdict(session)]
        elif session:
            rows = [
                pull_request
                for pull_request in catalog.list_pull_requests()
                if pull_request["url"] in session.pull_request_urls
            ]
        return WebhookEventRawResults(updated_raw_results=rows, deleted_raw_results=[])
