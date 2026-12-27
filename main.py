from port_ocean.context.ocean import ocean
from port_ocean.core.ocean_types import ASYNC_GENERATOR_RESYNC_TYPE

from factory.catalog import catalog
from factory.webhook import SessionWebhookProcessor
from factory.worker import get_worker
from kinds import ObjectKind


@ocean.on_start()
async def on_start() -> None:
    # Creating the worker registers its example agent before the first resync.
    get_worker()


@ocean.on_resync(ObjectKind.AGENT)
async def on_resync_agents(kind: str) -> ASYNC_GENERATOR_RESYNC_TYPE:
    yield catalog.list_agents()


@ocean.on_resync(ObjectKind.SESSION)
async def on_resync_sessions(kind: str) -> ASYNC_GENERATOR_RESYNC_TYPE:
    for row in await get_worker().fetch_sessions():
        catalog.apply_platform_session(row)
    yield catalog.list_sessions()


@ocean.on_resync(ObjectKind.PULL_REQUEST)
async def on_resync_pull_requests(kind: str) -> ASYNC_GENERATOR_RESYNC_TYPE:
    yield catalog.list_pull_requests()


ocean.add_webhook_processor("/webhook", SessionWebhookProcessor)
