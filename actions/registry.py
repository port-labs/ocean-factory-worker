from port_ocean.context.ocean import ocean

from actions.abort_executor import AbortExecutor
from actions.heartbeat_executor import HeartbeatExecutor
from actions.start_executor import StartExecutor


def register_action_executors() -> None:
    ocean.register_action_executor(StartExecutor())
    ocean.register_action_executor(AbortExecutor())
    ocean.register_action_executor(HeartbeatExecutor())
