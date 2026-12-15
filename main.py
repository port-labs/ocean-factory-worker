from typing import cast

from loguru import logger
from port_ocean.context.event import event
from port_ocean.context.ocean import ocean
from port_ocean.core.ocean_types import ASYNC_GENERATOR_RESYNC_TYPE

from actions.registry import register_action_executors
from factory.catalog import catalog
from factory.runtime_feature_schema import register_factory_executor_feature_schema
from factory.worker import get_worker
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
    config = ocean.integration_config
    get_worker(
        session_base_url=str(config.get("session_base_url") or "http://localhost:8000"),
        mock_step_seconds=float(config.get("mock_step_seconds") or 0.5),
    )
    try:
        await register_factory_executor_feature_schema()
    except Exception as error:
        logger.warning(f"Factory executor feature schema upsert failed: {error}")
    if not (
        ocean.app.config.actions_processor.enabled
        and ocean.app.config.event_listener.should_run_actions
    ):
        logger.info(
            "This instance does not process actions "
            "(set OCEAN__ACTIONS_PROCESSOR__ENABLED=true)"
        )


register_action_executors()
