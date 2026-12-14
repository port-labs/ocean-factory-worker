from __future__ import annotations

from typing import Any


class FactoryContract:
    """``task.stage.config`` from factory ``executor_settings.config``.

    Opaque to Port. Branch on these values instead of extra Ocean action names.
    """

    majors: tuple[str, ...] = ("v1",)

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config: dict[str, Any] = dict(config or {})

    @property
    def model(self) -> str:
        value = self.config.get("model")
        return str(value) if value else "mock"

    @property
    def playbook(self) -> str | None:
        value = self.config.get("playbook")
        return str(value) if value else None

    @property
    def mode(self) -> str | None:
        value = self.config.get("mode")
        return str(value) if value else None
