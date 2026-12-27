"""Runs agent sessions off the action workers. Subclass it in ``factory/worker.py``."""

import asyncio
from dataclasses import dataclass

from loguru import logger
from port_ocean.core.handlers.factory_executor.task import FactoryTaskEnvelope

from factory.catalog import SessionRecord
from factory.client import CheckpointFailed, Report, report_work_item
from factory.inputs import StartInputs


@dataclass
class LiveSession:
    task: FactoryTaskEnvelope | None
    record: SessionRecord
    supervisor: asyncio.Task[None]


async def report_safely(
    task: FactoryTaskEnvelope | None, session: SessionRecord, report: Report
) -> bool:
    """Report if the work came from the factory. Returns False once the try is closed."""
    if task is None:
        return True
    try:
        return await report_work_item(task, session, report)
    except Exception as error:
        logger.warning(f"Report for session {session.id} failed: {error}")
        return True


class SessionRunner:
    def __init__(self) -> None:
        self.live: dict[str, LiveSession] = {}

    async def start(self, inputs: StartInputs, port_token: str | None) -> SessionRecord:
        raise NotImplementedError

    async def run(self, inputs: StartInputs, session: SessionRecord) -> None:
        raise NotImplementedError

    async def dispatch(
        self, inputs: StartInputs, port_token: str | None
    ) -> SessionRecord:
        """Start the work in the background and return the session right away."""
        session = await self.start(inputs, port_token)
        if previous := self.live.pop(session.id, None):
            previous.supervisor.cancel()
        supervisor = asyncio.create_task(self._supervise(inputs, session))
        self.live[session.id] = LiveSession(inputs.task, session, supervisor)

        def forget(done: asyncio.Task[None]) -> None:
            if (live := self.live.get(session.id)) and live.supervisor is done:
                del self.live[session.id]

        supervisor.add_done_callback(forget)
        return session

    async def abort(self, session_id: str) -> bool:
        # Also call your platform's terminate-session API here: after a restart,
        # `live` is empty while the session may still be running there.
        live = self.live.pop(session_id, None)
        if live is None:
            return False
        live.supervisor.cancel()
        live.record.status = "cancelled"
        await report_safely(
            live.task,
            live.record,
            Report(outcome="error", retry=False, reason="Session aborted"),
        )
        return True

    async def _supervise(self, inputs: StartInputs, session: SessionRecord) -> None:
        """Send progress reports while run() works, and stop it when the try closes."""
        work = asyncio.create_task(self.run(inputs, session))
        interval = inputs.task.report.heartbeat_seconds if inputs.task else None
        try:
            while not work.done():
                await asyncio.wait({work}, timeout=interval or None)
                if not work.done() and not await report_safely(
                    inputs.task, session, Report(progress="Working")
                ):
                    session.status = "cancelled"
                    return
            await work
        except Exception as error:
            logger.exception(f"Session {session.id} failed: {error}")
            session.status = "error"
            # Failed checkpoints leave the try open, so don't close it with an error.
            if not isinstance(error, CheckpointFailed):
                await report_safely(
                    inputs.task,
                    session,
                    Report(outcome="error", retry=True, reason=str(error)),
                )
        finally:
            work.cancel()
