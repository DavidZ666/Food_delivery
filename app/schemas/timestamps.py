"""Shared UTC timestamps for order and delivery histories."""
import re
from datetime import datetime, timezone
from typing import Annotated

from pydantic import AfterValidator


_UTC_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z")


def _check_utc_timestamp(value: str) -> str:
    if not _UTC_TIMESTAMP.fullmatch(value):
        raise ValueError("created_at must be a UTC ISO 8601 timestamp ending in Z")
    datetime.fromisoformat(value)  # rejects impossible dates such as month 13
    return value


UtcTimestamp = Annotated[str, AfterValidator(_check_utc_timestamp)]


def utc_timestamp(now: datetime | None = None) -> str:
    """Format an aware time (default: now) as the stored created_at value."""
    now = datetime.now(timezone.utc) if now is None else now
    if now.tzinfo is None:
        raise ValueError("created_at requires a timezone-aware time")
    return now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
