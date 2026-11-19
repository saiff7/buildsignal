"""Deterministic value normalisers: dates, timestamps, booleans, numbers, lists and status vocabularies.

Every status vocabulary is explicit. Values outside the vocabulary either reject the row or map to
``UNKNOWN`` (never to a guessed status) depending on the field's policy.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime

DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%d-%b-%Y", "%d %b %Y", "%b %d, %Y", "%Y/%m/%d")


class NormalizationError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def is_blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def parse_date(value: str) -> date:
    text = value.strip()
    # Accept ISO timestamps for date fields (spreadsheet exports often add midnight times).
    if re.match(r"^\d{4}-\d{2}-\d{2}[T ]", text):
        text = text[:10]
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise NormalizationError("INVALID_DATE", "is not a recognised date (use YYYY-MM-DD)")


def parse_datetime(value: str) -> datetime:
    """Parse an ISO-8601 timestamp; naive values are interpreted as UTC. Returns naive UTC."""
    text = value.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        try:
            d = parse_date(text)
        except NormalizationError:
            raise NormalizationError("INVALID_TIMESTAMP", "is not a recognised ISO-8601 timestamp") from None
        return datetime(d.year, d.month, d.day)
    if dt.tzinfo is not None:
        dt = dt.astimezone(UTC).replace(tzinfo=None)
    return dt


_TRUE = {"yes", "y", "true", "t", "1", "x"}
_FALSE = {"no", "n", "false", "f", "0", ""}


def parse_bool(value: str) -> bool:
    text = value.strip().lower()
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    raise NormalizationError("INVALID_BOOLEAN", "is not a recognised yes/no value")


def parse_int(value: str) -> int:
    text = value.strip().upper().removeprefix("REV").removeprefix("R").strip()
    try:
        number = float(text)
    except ValueError:
        raise NormalizationError("INVALID_INTEGER", "is not a whole number") from None
    if number != int(number) or number < 0:
        raise NormalizationError("INVALID_INTEGER", "is not a non-negative whole number")
    return int(number)


def parse_decimal(value: str) -> float:
    text = value.strip().replace(",", "")
    try:
        number = float(text)
    except ValueError:
        raise NormalizationError("INVALID_NUMBER", "is not a number") from None
    if number < 0:
        raise NormalizationError("INVALID_NUMBER", "must not be negative")
    return number


def parse_list(value: str) -> list[str]:
    parts = re.split(r"[;,|]", value)
    seen: list[str] = []
    for p in parts:
        token = p.strip()
        if token and token not in seen:
            seen.append(token)
    return seen


def _key(value: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "_", value.strip().upper()).strip("_")


# canonical -> accepted synonyms (compared after upper-casing and collapsing punctuation)
ENUMS: dict[str, dict[str, tuple[str, ...]]] = {
    "activity_status": {
        "NOT_STARTED": ("NOT STARTED", "NS", "PLANNED", "TO DO"),
        "IN_PROGRESS": ("IN PROGRESS", "STARTED", "ACTIVE", "WIP"),
        "COMPLETE": ("COMPLETE", "COMPLETED", "FINISHED", "DONE"),
    },
    "priority": {
        "CRITICAL": ("CRITICAL", "CRIT"),
        "HIGH": ("HIGH", "H"),
        "NORMAL": ("NORMAL", "MEDIUM", "MED", "M"),
        "LOW": ("LOW", "L"),
    },
    "rfi_status": {
        "OPEN": ("OPEN", "PENDING RESPONSE", "AWAITING RESPONSE", "SUBMITTED"),
        "ANSWERED": ("ANSWERED", "RESPONDED"),
        "CLOSED": ("CLOSED",),
        "VOID": ("VOID", "VOIDED", "WITHDRAWN"),
    },
    "submittal_status": {
        "NOT_SUBMITTED": ("NOT SUBMITTED", "PLANNED"),
        "SUBMITTED": ("SUBMITTED", "OPEN"),
        "UNDER_REVIEW": ("UNDER REVIEW", "IN REVIEW", "PENDING REVIEW", "AWAITING REVIEW"),
        "APPROVED": ("APPROVED", "NO EXCEPTIONS TAKEN", "NET"),
        "APPROVED_AS_NOTED": ("APPROVED AS NOTED", "AAN", "MAKE CORRECTIONS NOTED", "MCN"),
        "REVISE_RESUBMIT": ("REVISE AND RESUBMIT", "REVISE & RESUBMIT", "R&R", "RR", "REVISE RESUBMIT"),
        "REJECTED": ("REJECTED",),
    },
    "delivery_status": {
        "SCHEDULED": ("SCHEDULED", "ORDERED", "CONFIRMED"),
        "IN_TRANSIT": ("IN TRANSIT", "SHIPPED"),
        "PARTIAL": ("PARTIAL", "PARTIALLY DELIVERED", "PARTIAL DELIVERY"),
        "DELIVERED": ("DELIVERED", "RECEIVED", "ON SITE"),
        "CANCELLED": ("CANCELLED", "CANCELED"),
    },
    "inspection_status": {
        "NOT_SCHEDULED": ("NOT SCHEDULED", "UNSCHEDULED", "TO BE SCHEDULED", "TBS"),
        "SCHEDULED": ("SCHEDULED", "BOOKED"),
        "COMPLETED": ("COMPLETED", "COMPLETE", "DONE"),
        "INCOMPLETE": ("INCOMPLETE", "PARTIAL", "NOT COMPLETED"),
        "CANCELLED": ("CANCELLED", "CANCELED"),
    },
    "inspection_result": {
        "PASS": ("PASS", "PASSED", "APPROVED", "ACCEPTED"),
        "FAIL": ("FAIL", "FAILED", "REJECTED", "NOT APPROVED"),
        "PARTIAL": ("PARTIAL PASS", "CONDITIONAL", "PASS WITH COMMENTS"),
    },
    "partner_status": {"ACTIVE": ("ACTIVE",), "INACTIVE": ("INACTIVE", "SUSPENDED", "TERMINATED")},
    "dependency_type": {
        "FS": ("FS", "FINISH TO START", "FINISH-TO-START"),
        "SS": ("SS", "START TO START"),
        "FF": ("FF", "FINISH TO FINISH"),
        "SF": ("SF", "START TO FINISH"),
    },
    "criticality": {"HIGH": ("HIGH", "CRITICAL", "H"), "MEDIUM": ("MEDIUM", "MED", "M"), "LOW": ("LOW", "L")},
}

# Enumerations that map unrecognised values to UNKNOWN instead of rejecting the row. The readiness
# engine then raises an explicit "unknown status" finding (fail-closed, never treated as approved).
UNKNOWN_ALLOWED = {"submittal_status", "delivery_status", "inspection_result"}

_LOOKUP: dict[str, dict[str, str]] = {
    name: {_key(syn): canonical for canonical, syns in mapping.items() for syn in (canonical, *syns)}
    for name, mapping in ENUMS.items()
}


def normalize_enum(enum_name: str, value: str) -> str:
    canonical = _LOOKUP[enum_name].get(_key(value))
    if canonical:
        return canonical
    if enum_name in UNKNOWN_ALLOWED:
        return "UNKNOWN"
    allowed = ", ".join(ENUMS[enum_name].keys())
    raise NormalizationError("INVALID_ENUM", f"is not an accepted value (accepted: {allowed})")


def normalize_trade(value: str) -> str:
    return _key(value)
