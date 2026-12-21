from port_ocean.context.ocean import ocean

from actions.abort_executor import AbortExecutor
from actions.create_executor import CreateExecutor
from actions.start_executor import StartExecutor
from factory.worker import example_worker_from_integration_config


def register_action_executors() -> None:
    worker = example_worker_from_integration_config()
    ocean.register_action_executor(CreateExecutor(worker))
    ocean.register_action_executor(StartExecutor(worker))
    ocean.register_action_executor(AbortExecutor(worker))
