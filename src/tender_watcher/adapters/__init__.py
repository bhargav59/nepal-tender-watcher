"""Source adapter registry."""

from tender_watcher.adapters.base import CaptchaDetectedError, NoticeAdapter
from tender_watcher.adapters.bolpatra import BolpatraAdapter
from tender_watcher.adapters.fixture import FixtureAdapter
from tender_watcher.adapters.ppmo import PpmoAdapter

ADAPTERS: dict[str, type[NoticeAdapter]] = {
    "ppmo": PpmoAdapter,
    "bolpatra": BolpatraAdapter,
    "fixture": FixtureAdapter,
}

__all__ = [
    "ADAPTERS",
    "BolpatraAdapter",
    "CaptchaDetectedError",
    "FixtureAdapter",
    "NoticeAdapter",
    "PpmoAdapter",
]
