from enum import Enum


class Role(str, Enum):
    ANALYST = "analyst"
    REVIEWER = "reviewer"
    VIEWER = "viewer"


class Stage(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Decision(str, Enum):
    APPROVE = "approve"
    HOLD = "hold"


class Verdict(str, Enum):
    """师傅独立复核后给出的返调结论。"""

    LOOSEN = "放松铆钉"
    TIGHTEN = "压紧铆钉"
    KEEP = "保持现状"
