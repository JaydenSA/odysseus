"""Minimal, dependency-free 5-field cron support (minute hour dom month dow).

Supports ``*``, lists (``1,5``), ranges (``1-5``) and steps (``*/15``, ``1-10/2``).
Day-of-week uses 0-6 with 0 = Sunday (7 is accepted as Sunday). As in standard
cron, when both day-of-month and day-of-week are restricted, a date matching
either one fires.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

FIELD_RANGES = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 6)]
FIELD_NAMES = ["minute", "hour", "day-of-month", "month", "day-of-week"]


class CronError(ValueError):
    pass


def _parse_field(text: str, low: int, high: int, name: str, dow: bool = False) -> set[int]:
    values: set[int] = set()
    for part in text.split(","):
        if not part:
            raise CronError(f"Empty item in {name} field.")
        step = 1
        if "/" in part:
            part, step_text = part.split("/", 1)
            if not step_text.isdigit() or int(step_text) < 1:
                raise CronError(f"Invalid step in {name} field.")
            step = int(step_text)
        if part == "*":
            start, end = low, high
        elif "-" in part:
            a, b = part.split("-", 1)
            if not (a.isdigit() and b.isdigit()):
                raise CronError(f"Invalid range in {name} field.")
            start, end = int(a), int(b)
        elif part.isdigit():
            start = int(part)
            end = high if step > 1 else start
        else:
            raise CronError(f"Invalid value {part!r} in {name} field.")
        if dow:
            start = 0 if start == 7 else start
            end = 6 if end == 7 and start != 7 else end
        if start < low or end > high or start > end:
            raise CronError(f"{name} value out of range ({low}-{high}).")
        values.update(range(start, end + 1, step))
    return values


def parse_cron(expression: str) -> list[set[int]]:
    fields = expression.split()
    if len(fields) != 5:
        raise CronError("Cron expression must have 5 fields: minute hour day month weekday.")
    parsed = [
        _parse_field(text, low, high, name, dow=(index == 4))
        for index, (text, (low, high), name) in enumerate(zip(fields, FIELD_RANGES, FIELD_NAMES))
    ]
    parsed.append(fields[2] != "*" and fields[4] != "*")  # type: ignore[arg-type]
    return parsed  # type: ignore[return-value]


def next_run(expression: str, after: datetime, timezone: str = "UTC") -> datetime:
    """Return the next fire time strictly after ``after`` (timezone-aware, in UTC)."""
    try:
        zone = ZoneInfo(timezone)
    except Exception as error:
        raise CronError(f"Unknown timezone: {timezone}") from error
    minutes, hours, days, months, weekdays, both = parse_cron(expression)
    current = after.astimezone(zone).replace(second=0, microsecond=0) + timedelta(minutes=1)
    limit = current + timedelta(days=366 * 5)
    while current < limit:
        if current.month not in months:
            current = (current.replace(day=1, hour=0, minute=0) + timedelta(days=32)).replace(day=1)
            continue
        cron_dow = (current.weekday() + 1) % 7
        day_ok = (
            (current.day in days or cron_dow in weekdays) if both
            else (current.day in days and cron_dow in weekdays)
        )
        if not day_ok:
            current = (current + timedelta(days=1)).replace(hour=0, minute=0)
            continue
        if current.hour not in hours:
            current = (current + timedelta(hours=1)).replace(minute=0)
            continue
        if current.minute not in minutes:
            current += timedelta(minutes=1)
            continue
        return current.astimezone(ZoneInfo("UTC"))
    raise CronError("Cron expression never fires within five years.")
