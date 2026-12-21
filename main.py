from typing import cast

from loguru import logger
from port_ocean.context.event import event
from port_ocean.context.ocean import ocean
from port_ocean.core.ocean_types import ASYNC_GENERATOR_RESYNC_TYPE

from actions.registry import register_action_executors
from factory.catalog import catalog
from factory.runtime_definition_schema import (
    register_factory_executor_definition_schema,
)
from integration import ObjectKind, SessionResourceConfig


@ocean.on_resync(ObjectKind.AGENT)
async def on_resync_agents(kind: str) -> ASYNC_GENERATOR_RESYNC_TYPE:
    agents = catalog.list_agents()
    if agents:
        yield agents


@ocean.on_resync(ObjectKind.SESSION)
async def on_resync_sessions(kind: str) -> ASYNC_GENERATOR_RESYNC_TYPE:
    _selector = cast(SessionResourceConfig, event.resource_config).selector
    sessions = catalog.list_sessions()
    if sessions:
        yield sessions


@ocean.on_resync(ObjectKind.PULL_REQUEST)
async def on_resync_pull_requests(kind: str) -> ASYNC_GENERATOR_RESYNC_TYPE:
    pull_requests = catalog.list_pull_requests()
    if pull_requests:
        yield pull_requests


@ocean.on_start()
async def on_start() -> None:
    logger.info("Starting Ocean factory worker")
    try:
        await register_factory_executor_definition_schema()
    except Exception as error:
        logger.warning(f"Factory executor definition schema upsert failed: {error}")
    if not (
        ocean.app.config.actions_processor.enabled
        and ocean.app.config.event_listener.should_run_actions
    ):
        logger.info(
            "This instance does not process actions "
            "(set OCEAN__ACTIONS_PROCESSOR__ENABLED=true)"
        )


register_action_executors()
