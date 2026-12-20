from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from loguru import logger

from factory.catalog import (
    DEFAULT_AGENT_ID,
    AgentRecord,
    SessionRecord,
    catalog,
)
from factory.client import CheckpointFailed, ReportResponse, report_work_item
from factory.provider_client import ProviderClient
from factory.task import Session, Task

# Keep mock steps short so unit tests and local runs finish quickly.
DEFAULT_MOCK_STEP_SECONDS = 0.05


@dataclass
class LiveWork:
    task: Task
    session: Session
    cancel: asyncio.Event = field(default_factory=asyncio.Event)
    background: asyncio.Task[None] | None = None


class FactoryExecutor:
    """Base class customers subclass. Ocean actions call ``dispatch`` / ``abort``.

    Fill in ``start`` (and optionally ``run``) in ``factory/worker.py``.
    """

    def __init__(
        self,
        *,
        session_base_url: str = "http://localhost:8000",
        mock_step_seconds: float = DEFAULT_MOCK_STEP_SECONDS,
        agent_id: str = DEFAULT_AGENT_ID,
        provider_client: ProviderClient | None = None,
    ) -> None:
        self.session_base_url = session_base_url.rstrip("/")
        self.mock_step_seconds = mock_step_seconds
        self.agent_id = agent_id
        self.provider_client = provider_client or ProviderClient()
        self._live: dict[str, LiveWork] = {}

    def live(self, session_id: str) -> LiveWork | None:
        return self._live.get(session_id)

    async def start(self, task: Task) -> Session:
        """Open or continue a session. Must return in seconds, not after the work finishes."""
        raise NotImplementedError

    async def run(self, task: Task, session: Session) -> None:
        """Agent loop. Report is the only finish path — call ``task.report(outcome=...)``."""
        await self._mock_run(task, session)

    async def abort(self, session_id: str) -> bool:
        live = self._live.get(session_id)
        if live is not None:
            live.cancel.set()
            if live.background is not None:
                live.background.cancel()
            logger.info(f"Aborted factory session {session_id}")
            return True
        terminated = await self.provider_client.abort_sessions_matching(session_id)
        if terminated > 0:
            logger.info(
                f"Terminated {terminated} provider session(s) matching {session_id}"
            )
            return True
        return False

    async def heartbeat(
        self, session_id: str, progress: str | None = None
    ) -> ReportResponse | None:
        live = self._live.get(session_id)
        if live is None:
            return None
        response = await report_work_item(
            live.task,
            progress=progress or "Heartbeat",
            session=live.session,
        )
        if not response.open:
            live.cancel.set()
        return response

    async def dispatch(self, task: Task) -> Session:
        """Start work off the Ocean action worker and return session id + url."""
        session = await self.start(task)
        await self.provider_client.attach_session_trace(session.id, task.stage_run)
        live = LiveWork(task=task, session=session)
        self._live[session.id] = live
        live.background = asyncio.create_task(
            self._run_background(live),
            name=f"factory-session-{session.id}",
        )
        session_id = session.id

        def _drop_live(_task: asyncio.Task[None]) -> None:
            self._live.pop(session_id, None)

        live.background.add_done_callback(_drop_live)
        return session

    async def _run_background(self, live: LiveWork) -> None:
        try:
            await self._heartbeat_until_done(live)
        except asyncio.CancelledError:
            logger.info(f"Factory session {live.session.id} cancelled")
        except CheckpointFailed as error:
            logger.warning(
                f"Factory session {live.session.id} checkpoints failed: {error.checks}"
            )
        except Exception as error:
            logger.exception(f"Factory session {live.session.id} failed: {error}")
            try:
                await report_work_item(
                    live.task,
                    outcome="error",
                    retry=True,
                    reason=str(error),
                    session=live.session,
                )
            except Exception as report_error:
                logger.warning(
                    f"Failed to report error for session {live.session.id}: {report_error}"
                )
        finally:
            self._live.pop(live.session.id, None)

    async def _heartbeat_until_done(self, live: LiveWork) -> None:
        run_task = asyncio.create_task(self.run(live.task, live.session))
        interval = max(live.task.reporting.heartbeat_seconds, 0)
        try:
            while not run_task.done():
                if live.cancel.is_set():
                    run_task.cancel()
                    try:
                        await run_task
                    except (asyncio.CancelledError, Exception):
                        return
                    return
                timeout = interval if interval > 0 else 0.01
                done, _ = await asyncio.wait({run_task}, timeout=timeout)
                if run_task in done:
                    await run_task
                    return
                response = None
                try:
                    response = await report_work_item(
                        live.task,
                        progress="Working",
                        session=live.session,
                    )
                except Exception as error:
                    logger.warning(
                        f"Progress report failed for session {live.session.id}: {error}"
                    )
                    continue
                if not response.open:
                    logger.info(
                        f"Factory try closed for session {live.session.id}; stopping"
                    )
                    live.cancel.set()
                    run_task.cancel()
                    try:
                        await run_task
                    except (asyncio.CancelledError, Exception):
                        return
                    return
        finally:
            if not run_task.done():
                run_task.cancel()
                try:
                    await run_task
                except (asyncio.CancelledError, Exception):
                    pass

    async def _mock_run(self, task: Task, session: Session) -> None:
        """Deterministic stand-in for a paid LLM. Replace in ``worker.py``."""
        stage_config = task.stage.config
        model_value = stage_config.get("model")
        stage_model = str(model_value) if model_value else "mock"
        record = catalog.get_session(session.id)
        if record is not None:
            record.status = "running"
            catalog.upsert_session(record)

        await asyncio.sleep(self.mock_step_seconds)
        if self._cancelled(session.id):
            return

        artifacts = self._mock_artifacts(task)
        usage = {
            "input_tokens": 12,
            "output_tokens": 4,
            "cost_usd": 0.0,
        }
        if record is not None:
            record.input_tokens = int(usage["input_tokens"])
            record.output_tokens = int(usage["output_tokens"])
            record.cost_usd = float(usage["cost_usd"])
            record.model = stage_model
            catalog.upsert_session(record)

        try:
            response = await report_work_item(
                task,
                outcome="success",
                artifacts=artifacts,
                usage=usage,
                session=session,
                progress="Mock agent finished",
            )
        except CheckpointFailed:
            # Cookie-cutter: one more attempt with the same artifacts so 422 handling is visible.
            response = await report_work_item(
                task,
                outcome="success",
                artifacts=artifacts,
                usage=usage,
                session=session,
                progress="Retried after checkpoint failure",
            )

        if record is not None:
            if response.status_code == 200:
                record.status = "ended"
            catalog.apply_vendor_session_pull_requests(
                record.id,
                {"artifacts": artifacts},
            )
            catalog.upsert_session(record)

    def _cancelled(self, session_id: str) -> bool:
        live = self._live.get(session_id)
        if live is None:
            return True
        return live.cancel.is_set()

    def _mock_artifacts(self, task: Task) -> dict[str, Any]:
        required = (
            task.expected_output.get("required") if task.expected_output else None
        )
        if isinstance(required, list) and "pr_url" in required:
            return {"pr_url": "https://github.com/example/repo/pull/1"}
        artifacts = (
            task.inputs.get("artifacts") if isinstance(task.inputs, dict) else None
        )
        if isinstance(artifacts, dict) and artifacts:
            return dict(artifacts)
        return {"pr_url": "https://github.com/example/repo/pull/1"}

    def session_url(self, session_id: str) -> str:
        return f"{self.session_base_url}/sessions/{session_id}"

    def remember_session(
        self,
        *,
        session_id: str,
        title: str,
        model: str,
        prompt: str,
        agent_id: str | None = None,
    ) -> SessionRecord:
        agent_id = agent_id or self.agent_id
        catalog.ensure_agent(
            AgentRecord(
                id=agent_id,
                name="Example factory worker",
                model=model,
                prompt=prompt or "Example factory worker",
                url=f"{self.session_base_url}/agents/{agent_id}",
            )
        )
        record = SessionRecord(
            id=session_id,
            title=title,
            url=self.session_url(session_id),
            agent_id=agent_id,
            model=model,
            prompt=prompt,
            status="running",
        )
        return catalog.upsert_session(record)
