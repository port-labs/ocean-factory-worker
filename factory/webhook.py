"""Live session status from your platform's webhooks.

Served at ``{OCEAN__BASE_URL}/integration/webhook``. The body looks like
``{"session": <row>}``, with the row described in ``ExampleWorker.fetch_sessions``,
and the ``x-signature`` header holds the HMAC-SHA256 of the raw body, in hex, using
``webhookSigningSecret``. Requests are rejected while the secret is unset.
"""

import hashlib
import hmac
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
        request = self.event._original_request
        if not secret or request is None:
            return False
        expected = hmac.new(
            secret.encode(), await request.body(), hashlib.sha256
        ).hexdigest()
        signature = headers.get("x-signature", "").removeprefix("sha256=")
        return hmac.compare_digest(expected.encode(), signature.encode())

    async def validate_payload(self, payload: EventPayload) -> bool:
        session = payload.get("session")
        return isinstance(session, dict) and "id" in session

    async def handle_event(
        self, payload: EventPayload, resource: ResourceConfig
    ) -> WebhookEventRawResults:
        session = catalog.apply_platform_session(payload["session"])
        rows = []
        if session and resource.kind == ObjectKind.SESSION:
            rows = [asdict(session)]
        elif session:
            rows = catalog.pull_requests_of(session)
        return WebhookEventRawResults(updated_raw_results=rows, deleted_raw_results=[])
