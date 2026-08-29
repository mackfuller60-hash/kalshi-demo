from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from app.constants import ET

ET_ZONE = ZoneInfo(ET)


def is_thursday_halt(now: datetime, trading_active: bool = True) -> bool:
    if not trading_active:
        return True
    local = now.astimezone(ET_ZONE)
    if local.weekday() != 3:
        return False
    minutes = local.hour * 60 + local.minute
    return 180 <= minutes < 300
