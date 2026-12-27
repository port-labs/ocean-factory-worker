from typing import Any

from loguru import logger
from port_ocean.context.ocean import ocean
from port_ocean.core.handlers.actions.abstract_executor import AbstractExecutor
from port_ocean.core.handlers.webhook.abstract_webhook_processor import (
    AbstractWebhookProcessor,
)
from port_ocean.core.models import IntegrationRun


class AbstractFactoryExecutor(AbstractExecutor):
    # AbstractExecutor only annotates this, and registering an executor reads it.
    WEBHOOK_PROCESSOR_CLASS: type[AbstractWebhookProcessor] | None = None
    ACTION_ICON = "AI"
    ACTION_EXECUTION_IDENTITIES = ("actor", "service_account")

    async def is_close_to_rate_limit(self, run: IntegrationRun) -> bool:
        return False

    async def get_remaining_seconds_until_rate_limit(
        self, run: IntegrationRun
    ) -> float:
        return 0.0

    async def upsert_entity(self, kind: str, raw: dict[str, Any]) -> None:
        """Show a change in the catalog right away. A failure must not fail the run."""
        try:
            await ocean.register_raw(kind, [raw])
        except Exception as error:
            logger.warning(f"Failed to upsert {kind} into the catalog: {error}")
