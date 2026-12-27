from enum import StrEnum


class ObjectKind(StrEnum):
    AGENT = "agent"
    SESSION = "session"
    PULL_REQUEST = "pull_request"
