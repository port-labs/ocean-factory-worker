"""Runs agent sessions in the background. Your platform goes in ``factory/worker.py``."""

import asyncio
from abc import ABC, abstractmethod
from typing import Any

from loguru import logger
from port_ocean.core.handlers.factory_executor.task import FactoryTaskEnvelope

from factory.catalog import SessionRecord, catalog, publish_session
from factory.client import Report, report_work_item
from factory.inputs import StartInputs


async def report_safely(task: FactoryTaskEnvelope | None, report: Report) -> bool:
    """Report if the work came from the factory. Returns False once the try is closed."""
    if task is None:
        return True
    try:
        return await report_work_item(task, report)
    except Exception as error:
        logger.warning(f"Report for stage run {task.stage_run} failed: {error}")
        return True


class SessionRunner(ABC):
    def __init__(self) -> None:
        self.live: dict[str, asyncio.Task[None]] = {}

    @abstractmethod
    async def create_agent(self, name: str, model: str, instructions: str) -> str: ...

    @abstractmethod
    async def start(
        self, inputs: StartInputs, port_token: str | None
    ) -> SessionRecord: ...

    @abstractmethod
    async def run(self, inputs: StartInputs, session: SessionRecord) -> None: ...

    @abstractmethod
    async def terminate(self, session_id: str) -> None: ...

    @abstractmethod
    async def fetch_sessions(self) -> list[dict[str, Any]]: ...

    async def dispatch(
        self, inputs: StartInputs, port_token: str | None
    ) -> SessionRecord:
        """Start the work in the background and return the session right away."""
        session = await self.start(inputs, port_token)
        if previous := self.live.pop(session.id, None):
            previous.cancel()
        supervisor = asyncio.create_task(self._supervise(inputs, session))
        self.live[session.id] = supervisor

        def forget(done: asyncio.Task[None]) -> None:
            if self.live.get(session.id) is done:
                del self.live[session.id]

        supervisor.add_done_callback(forget)
        return session

    async def abort(self, session_id: str) -> bool:
        """Stop a session. Returns False if this process was not running it.

        The factory calls this after it has closed the try, so nothing is reported.
        """
        supervisor = self.live.pop(session_id, None)
        if supervisor:
            supervisor.cancel()
        # Also reaches sessions started before a restart, which `live` has forgotten.
        await self.terminate(session_id)
        session = catalog.sessions.get(session_id)
        if session and session.status == "running":
            session.status = "cancelled"
        return supervisor is not None

    async def _supervise(self, inputs: StartInputs, session: SessionRecord) -> None:
        work = asyncio.create_task(self.run(inputs, session))
        try:
            if not await self._report_progress(inputs.task, work):
                logger.info(f"The try closed; stopping session {session.id}")
                work.cancel()
                await self.terminate(session.id)
                session.status = "cancelled"
        except Exception as error:
            logger.exception(f"Session {session.id} failed: {error}")
            session.status = "failed"
            # The next try gets the reason as feedback. Ignored if this try is closed.
            await report_safely(
                inputs.task,
                Report(outcome="failed", retry=True, reason=str(error)[:10_000]),
            )
        finally:
            work.cancel()
        await publish_session(session)

    async def _report_progress(
        self, task: FactoryTaskEnvelope | None, work: asyncio.Task[None]
    ) -> bool:
        """Send heartbeats until the work is done. Returns False if the try closed first."""
        interval = task.report.heartbeat_seconds if task else None
        while not work.done():
            await asyncio.wait({work}, timeout=interval or None)
            if not work.done() and not await report_safely(
                task, Report(progress="Working")
            ):
                return False
        await work
        return True
